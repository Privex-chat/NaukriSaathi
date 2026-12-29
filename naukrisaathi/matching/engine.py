"""
Matching engine — finds workers matching employer queries.
Uses taxonomy + IndicBERT embedding + pgvector cosine similarity.
Supports geo-distance filtering and language preference.

PERF NOTE (2026-04 optimisation):
  embed_search_query() is synchronous CPU work that used to block the
  entire async event loop.  geocode() is async I/O that used to run
  *after* the DB search.  Both are now launched together with
  asyncio.gather + run_in_executor so they execute in parallel, saving
  ~2-4 s per search call.
"""

import asyncio
from datetime import datetime, timezone

from intelligence.skills_taxonomy import resolve_skill, get_canonical_display_name
from intelligence.embedding_service import embed_search_query
from intelligence.geo_service import geocode, filter_by_distance, DEFAULT_RADIUS_KM
from integrations.supabase_client import search_workers
from utils.logger import get_logger, log_info, log_warning
from utils.profile_score import calculate_profile_score

logger = get_logger("matching.engine")


def _apply_trust_filters(results: list[dict],
                          preferred_gender: str | None,
                          verified_only: bool) -> list[dict]:
    """
    Hard safety filters. Never relaxed by the fallback passes — an employer
    who asked for verified/female workers must not silently receive others.
    Workers with unknown gender are EXCLUDED when a gender filter is active.
    """
    if verified_only:
        results = [r for r in results
                   if r.get("verification_status") == "verified"]
    if preferred_gender:
        pg = preferred_gender.lower()
        results = [r for r in results
                   if (r.get("gender") or "").lower() == pg]
    return results


def _recency_score(updated_at) -> float:
    """1.0 = active this week, decaying to 0.2 for stale profiles."""
    if not updated_at:
        return 0.5
    try:
        if isinstance(updated_at, str):
            dt = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        else:
            dt = updated_at
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        days = (datetime.now(timezone.utc) - dt).days
    except Exception:
        return 0.5
    if days <= 7:
        return 1.0
    if days <= 30:
        return 0.7
    if days <= 90:
        return 0.4
    return 0.2


def rank_workers(results: list[dict]) -> list[dict]:
    """
    Composite ranking — replaces raw similarity/distance ordering.

    Weights:
      similarity   0.25  (semantic match to the query)
      closeness    0.25  (geo distance, 0 beyond 25 km)
      rating       0.20  (Bayesian average, prior 3.5★ weight 2)
      verified     0.15  (trusted badge)
      completeness 0.10  (profile score)
      recency      0.05  (recently active profiles rank higher)
    """
    def score(w: dict) -> float:
        sim = w.get("similarity")
        sim = float(sim) if sim is not None else 0.5

        dist = w.get("_distance_km")
        closeness = 0.5 if dist is None else max(0.0, 1.0 - float(dist) / 25.0)

        cnt = w.get("rating_count") or 0
        total = w.get("rating_sum") or 0
        rating = ((total + 3.5 * 2) / (cnt + 2)) / 5.0

        verified = 1.0 if w.get("verification_status") == "verified" else 0.0
        completeness = calculate_profile_score(w)["score"] / 100.0
        recency = _recency_score(w.get("updated_at"))

        return (0.25 * sim + 0.25 * closeness + 0.20 * rating
                + 0.15 * verified + 0.10 * completeness + 0.05 * recency)

    ranked = [dict(w) for w in results]
    for w in ranked:
        w["_rank_score"] = round(score(w), 4)
    ranked.sort(key=lambda w: w["_rank_score"], reverse=True)
    return ranked


async def find_workers(skill_query: str, area: str | None = None,
                        city: str | None = None,
                        max_results: int = 5,
                        similarity_threshold: float = 0.65,
                        preferred_language: str | None = None,
                        preferred_gender: str | None = None,
                        verified_only: bool = False,
                        geo_max_radius_km: float = DEFAULT_RADIUS_KM,
                        exclude_worker_ids: list | None = None) -> list[dict]:
    """
    Find matching workers for an employer query.

    Steps:
    1. Resolve skill query to canonical key via taxonomy.
    2. Launch embedding generation (CPU, thread pool) and geocoding
       (async I/O) **in parallel** with asyncio.gather — this is the
       key performance optimisation; previously these ran sequentially.
    3. Query pgvector for similar workers (with optional language filter).
    4. Apply geo distance filter using coordinates from step 2.
    5. If too few results, relax filters and retry (2 fallback passes).

    ``exclude_worker_ids`` — list of worker UUIDs to skip during
    multi-search sessions so the second search shows fresh workers.
    """
    exclude_set = set(exclude_worker_ids or [])

    # ── Step 1: Resolve canonical skill ──────────────────────────────
    canonical_skill = resolve_skill(skill_query)
    if not canonical_skill:
        canonical_skill = skill_query.lower().replace(" ", "_")
        log_warning(logger, "Could not resolve skill to taxonomy, using raw",
                    raw=skill_query, resolved=canonical_skill)

    # Over-fetch so exclusions + geo filtering still leave max_results workers.
    over_fetch = max_results * 3
    if exclude_set:
        over_fetch = max(over_fetch, max_results * 3 + len(exclude_set))

    # ── Steps 2 & 4 combined — parallel embedding + geocoding ────────
    #
    # embed_search_query() calls model.encode() which is synchronous
    # CPU work.  Running it on the event loop blocks all other coroutines.
    # We push it into a thread-pool executor so it runs truly concurrently
    # with the async geocode() Nominatim HTTP call (which has its own
    # 1.1 s rate-limit sleep).  Both resolve before the DB query fires.
    loop = asyncio.get_running_loop()
    embedding, employer_coords = await asyncio.gather(
        loop.run_in_executor(
            None,                          # default ThreadPoolExecutor
            embed_search_query,            # CPU-bound — off the event loop
            skill_query, area, city,
        ),
        geocode(area, city),              # I/O-bound — keeps event loop free
    )

    # ── Step 3: Search with full filters ─────────────────────────────
    results = await search_workers(
        canonical_skill=canonical_skill,
        city=city or "",
        area=area,
        embedding=embedding,
        limit=over_fetch,
        similarity_threshold=similarity_threshold,
        preferred_language=preferred_language,
        preferred_gender=preferred_gender,
        verified_only=verified_only,
        exclude_worker_ids=list(exclude_set),
    )

    # Apply exclusion filter early — no point geo-filtering workers we'll drop.
    if exclude_set:
        results = [r for r in results if r.get("id") not in exclude_set]

    # Trust filters are hard constraints — applied on every pass, never relaxed.
    results = _apply_trust_filters(results, preferred_gender, verified_only)

    log_info(logger, "Worker search results",
             skill=canonical_skill, city=city, area=area,
             language=preferred_language,
             gender=preferred_gender, verified_only=verified_only,
             excluded=len(exclude_set),
             results_count=len(results))

    # ── Step 4: Geo-filter (employer_coords computed in parallel above) ──
    if employer_coords and results:
        employer_lat, employer_lng = employer_coords
        results = filter_by_distance(results, employer_lat, employer_lng, geo_max_radius_km)
        log_info(logger, "Geo-filtered results",
                 employer_lat=employer_lat, employer_lng=employer_lng,
                 after_filter=len(results))

    # ── Step 5a: Relax area filter if too few results ─────────────────
    if len(results) < 3 and area:
        log_info(logger, "Too few results, relaxing area filter")
        relaxed = await search_workers(
            canonical_skill=canonical_skill,
            city=city or "",
            area=None,
            embedding=embedding,
            limit=over_fetch,
            similarity_threshold=similarity_threshold * 0.85,
            preferred_language=preferred_language,
            preferred_gender=preferred_gender,
            verified_only=verified_only,
            exclude_worker_ids=list(exclude_set),
        )
        if exclude_set:
            relaxed = [r for r in relaxed if r.get("id") not in exclude_set]
        relaxed = _apply_trust_filters(relaxed, preferred_gender, verified_only)
        # Reuse employer_coords already computed above — no second geocode call.
        if employer_coords and relaxed:
            relaxed = filter_by_distance(
                relaxed, employer_coords[0], employer_coords[1],
                geo_max_radius_km * 1.5,
            )

        existing_ids = {r.get("id") for r in results}
        for r in relaxed:
            if r.get("id") not in existing_ids:
                results.append(r)
                existing_ids.add(r.get("id"))
            if len(results) >= max_results:
                break

    # ── Step 5b: Broader search (no language filter) if still too few ──
    if len(results) < 3:
        log_info(logger, "Still too few results, trying broader search")
        broader = await search_workers(
            canonical_skill=canonical_skill,
            city=city or "",
            area=None,
            embedding=embedding,
            limit=over_fetch,
            similarity_threshold=0.4,
            preferred_language=None,
            preferred_gender=preferred_gender,
            verified_only=verified_only,
            exclude_worker_ids=list(exclude_set),
        )
        if exclude_set:
            broader = [r for r in broader if r.get("id") not in exclude_set]
        broader = _apply_trust_filters(broader, preferred_gender, verified_only)
        if employer_coords and broader:
            broader = filter_by_distance(
                broader, employer_coords[0], employer_coords[1],
                geo_max_radius_km * 2,
            )

        existing_ids = {r.get("id") for r in results}
        for r in broader:
            if r.get("id") not in existing_ids:
                results.append(r)
                existing_ids.add(r.get("id"))
            if len(results) >= max_results:
                break

    # ── Final composite ranking — best first, not just most similar ──
    results = rank_workers(results)
    return results[:max_results]


def format_worker_result(worker: dict, index: int, language: str = "hinglish") -> str:
    """Format a single worker result for display in WhatsApp."""
    name = worker.get("name", "Worker")
    phone = worker.get("phone", "N/A")

    # Show all skills if multi-skill
    skills_list = worker.get("skills") or []
    primary_skill = worker.get("canonical_skill", "")
    if skills_list:
        all_skills = [primary_skill] + [s for s in skills_list if s != primary_skill]
        skill_display = " + ".join(get_canonical_display_name(s) for s in all_skills[:3])
    else:
        skill_display = get_canonical_display_name(primary_skill)

    area = worker.get("area", "")
    city = worker.get("city", "")
    experience = worker.get("experience_years")
    languages = worker.get("languages", [])
    distance_km = worker.get("_distance_km")

    location = f"{area}, {city}" if area else city
    if distance_km is not None:
        location += f" (~{distance_km} km)"

    # Trusted badge — the one place a check mark earns its keep
    badge_str = " ✅ Verified" if worker.get("verification_status") == "verified" else ""

    # Second line: skill · experience · rating
    parts = [skill_display]
    if experience:
        if language == "hindi":
            parts.append(f"{experience} साल अनुभव")
        elif language == "english":
            parts.append(f"{experience} yrs exp")
        elif language == "punjabi":
            parts.append(f"{experience} saal tajurba")
        elif language == "marathi":
            parts.append(f"{experience} वर्षे अनुभव")
        else:
            parts.append(f"{experience} saal exp")
    rating_count = worker.get("rating_count") or 0
    if rating_count > 0:
        avg = (worker.get("rating_sum") or 0) / rating_count
        parts.append(f"⭐ {avg:.1f} ({rating_count})")
    detail_line = " · ".join(parts)

    lang_str = f"\n{', '.join(languages)}" if languages else ""

    return (
        f"{index}. {name}{badge_str}\n"
        f"{phone}\n"
        f"{detail_line}\n"
        f"{location}"
        f"{lang_str}"
    )


def format_results_message(workers: list[dict], language: str = "hinglish",
                           include_header: bool = True) -> str:
    """Format all search results into a WhatsApp message."""
    if not workers:
        if language == "hindi":
            return "माफ कीजिए, आपके इलाके में कोई वर्कर नहीं मिला। कृपया बाद में दोबारा कोशिश करें।"
        elif language == "english":
            return "Sorry, no workers found in your area. Please try again later."
        elif language == "punjabi":
            return "Sorry, tere area vich koi worker nahi milya. Baad vich try karo."
        elif language == "marathi":
            return "माफ करा, तुमच्या भागात कोणताही worker मिळाला नाही. कृपया नंतर पुन्हा प्रयत्न करा."
        else:
            return "Sorry, aapke area mein koi worker nahi mila. Baad mein try karo."

    lines = []
    for i, w in enumerate(workers, 1):
        lines.append(format_worker_result(w, i, language))

    if language == "hindi":
        header = "✅ ये रहे आपके इलाके के वर्कर:\n"
        footer = "\n\nसीधे फोन करें। शुभकामनाएं! 🙏"
    elif language == "english":
        header = "✅ Here are workers in your area:\n"
        footer = "\n\nCall them directly. Good luck! 🙏"
    elif language == "punjabi":
        header = "✅ Eh hain tere area de workers:\n"
        footer = "\n\nSeedha call karo. Good luck! 🙏"
    elif language == "marathi":
        header = "✅ हे तुमच्या भागातील workers आहेत:\n"
        footer = "\n\nथेट कॉल करा. शुभेच्छा! 🙏"
    else:
        header = "✅ Yahan hain aapke area ke workers:\n"
        footer = "\n\nDirect call karein. Good luck! 🙏"

    body = "\n\n".join(lines) + footer
    return (header + body) if include_header else body


def serialize_results(workers: list[dict]) -> list[dict]:
    """Serialize worker results for storage in searches.results_data.
    Strips embedding and internal fields."""
    serialized = []
    for w in workers:
        serialized.append({
            "id": str(w.get("id")) if w.get("id") else None,
            "name": w.get("name"),
            "phone": w.get("phone"),
            "canonical_skill": w.get("canonical_skill"),
            "skills": w.get("skills", []),
            "area": w.get("area"),
            "city": w.get("city"),
            "experience_years": w.get("experience_years"),
            "languages": w.get("languages", []),
            "gender": w.get("gender"),
            "verification_status": w.get("verification_status"),
            "rating_sum": w.get("rating_sum") or 0,
            "rating_count": w.get("rating_count") or 0,
            "photo_url": w.get("photo_url"),
            "voice_intro_url": w.get("voice_intro_url"),
            "_distance_km": w.get("_distance_km"),
        })
    return serialized