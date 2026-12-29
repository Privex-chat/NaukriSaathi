"""
Admin dashboard routes — protected by HTTP Basic Auth.
Includes: dashboard, workers, searches, analytics, conversations.
"""

import asyncio
import secrets
import math
import json
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse
from fastapi import APIRouter, Request, Depends, HTTPException, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates

from integrations.supabase_client import (
    fetch_all_rows,
    get_worker_count, get_today_search_stats, get_total_revenue,
    get_recent_searches, get_all_workers, set_worker_active, clear_worker_ping,
    get_searches, get_client,
    create_worker, update_worker_embedding, get_worker_by_phone,
    get_worker_lead_stats, get_followup_stats,
    get_pending_verifications, set_verification_result,
    get_verification_signed_url,
    get_pending_approvals, get_pending_approval_count, set_approval_result,
    get_user_language,
    get_messages_for_phone, get_reported_employers,
)
from intelligence.skills_taxonomy import (
    get_all_canonical_keys, resolve_skill, get_canonical_display_name,
)
from intelligence.embedding_service import embed_worker_profile
from intelligence.geo_service import geocode
from utils.phone import normalise_phone
from utils.logger import get_logger, log_error, log_info

logger = get_logger("admin.routes")

router = APIRouter(prefix="/admin", tags=["admin"])
security = HTTPBasic()
templates = Jinja2Templates(directory="admin/templates")

_admin_username: str = "admin"
_admin_password: str = "change_this_strong_password"
_bg_tasks: set[asyncio.Task] = set()


def init_admin(username: str, password: str, app_env: str = "development"):
    """Initialise admin credentials and expose app_env to all templates."""
    global _admin_username, _admin_password
    _admin_username = username
    _admin_password = password
    # Make app_env available as a global in every Jinja2 template
    templates.env.globals["app_env"] = app_env


def verify_admin(credentials: HTTPBasicCredentials = Depends(security)):
    correct_user = secrets.compare_digest(credentials.username, _admin_username)
    correct_pass = secrets.compare_digest(credentials.password, _admin_password)
    if not (correct_user and correct_pass):
        raise HTTPException(
            status_code=401, detail="Unauthorized",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def verify_same_origin(request: Request) -> None:
    """
    CSRF guard for browser POSTs to the Basic-Auth admin panel.
    Rejects cross-site Fetch Metadata or mismatched Origin/Referer hosts while
    still allowing non-browser CLI requests that omit those headers.
    """
    fetch_site = request.headers.get("sec-fetch-site", "").lower()
    if fetch_site == "cross-site":
        raise HTTPException(status_code=403, detail="Cross-site request blocked")

    src = request.headers.get("origin") or request.headers.get("referer") or ""
    if src:
        parsed_src = urlparse(src)
        expected_host = request.headers.get("host", "") or request.url.netloc
        if not parsed_src.netloc or parsed_src.netloc.lower() != expected_host.lower():
            raise HTTPException(status_code=403, detail="Origin mismatch")


# ─── Pagination Helper (shared from supabase_client) ──────────
_fetch_all_rows = fetch_all_rows


# ─── Analytics Helper Queries ──────────────────────────────────

async def _get_funnel_stats(days: int = 7) -> dict:
    """Get funnel conversion stats from events table."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("events").select("event_type").gte("created_at", cutoff),
        )

        counts = {}
        for r in rows:
            et = r.get("event_type", "")
            counts[et] = counts.get(et, 0) + 1

        return {
            "first_message": counts.get("first_message", 0),
            "language_selected": counts.get("language_selected", 0),
            "intent_worker": counts.get("worker_registration_started", 0),
            "intent_employer": counts.get("employer_search_started", 0),
            "worker_completed": counts.get("worker_registration_completed", 0),
            "employer_payment_sent": counts.get("employer_payment_link_sent", 0),
            "employer_paid": counts.get("employer_payment_completed", 0),
            "employer_results": counts.get("employer_results_sent", 0),
            "no_workers_found": counts.get("employer_no_workers_found", 0),
            "resets": counts.get("reset_triggered", 0),
            "voice_notes": counts.get("voice_note_received", 0),
            "returning_users": counts.get("returning_user", 0),
        }
    except Exception as e:
        log_error(logger, "Failed to get funnel stats", error=str(e))
        return {}


async def _get_daily_stats(days: int = 30) -> list[dict]:
    """Get daily registration and search counts."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

        worker_rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("workers").select("created_at").gte("created_at", cutoff),
        )
        search_rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("searches").select(
                "created_at, paid, waived, amount_paise"
            ).gte("created_at", cutoff),
        )
        event_rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("events").select(
                "created_at, event_type"
            ).gte("created_at", cutoff).in_("event_type", ["first_message"]),
        )

        daily = {}
        for d in range(days):
            date = (datetime.now(timezone.utc) - timedelta(days=d)).strftime("%Y-%m-%d")
            daily[date] = {"date": date, "new_users": 0, "workers": 0,
                           "searches": 0, "paid": 0, "revenue": 0}

        for w in worker_rows:
            dt = w.get("created_at", "")[:10]
            if dt in daily:
                daily[dt]["workers"] += 1

        for s in search_rows:
            dt = s.get("created_at", "")[:10]
            if dt in daily:
                daily[dt]["searches"] += 1
                if s.get("paid"):
                    daily[dt]["paid"] += 1
                    daily[dt]["revenue"] += int(s.get("amount_paise") or 0)

        for e in event_rows:
            dt = e.get("created_at", "")[:10]
            if dt in daily:
                daily[dt]["new_users"] += 1

        return sorted(daily.values(), key=lambda x: x["date"])
    except Exception as e:
        log_error(logger, "Failed to get daily stats", error=str(e))
        return []


async def _get_skill_distribution() -> list[dict]:
    """Get worker count by skill."""
    try:
        rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("workers").select("canonical_skill, is_active"),
        )

        skills = {}
        for r in rows:
            s = r.get("canonical_skill", "unknown")
            if s not in skills:
                skills[s] = {"skill": s, "total": 0, "active": 0}
            skills[s]["total"] += 1
            if r.get("is_active"):
                skills[s]["active"] += 1

        return sorted(skills.values(), key=lambda x: x["total"], reverse=True)
    except Exception as e:
        log_error(logger, "Failed to get skill distribution", error=str(e))
        return []


async def _get_city_distribution() -> list[dict]:
    """Get worker count by city."""
    try:
        rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("workers").select("city, is_active"),
        )

        cities = {}
        for r in rows:
            c = r.get("city", "unknown")
            if c not in cities:
                cities[c] = {"city": c, "total": 0, "active": 0}
            cities[c]["total"] += 1
            if r.get("is_active"):
                cities[c]["active"] += 1

        return sorted(cities.values(), key=lambda x: x["total"], reverse=True)
    except Exception as e:
        log_error(logger, "Failed to get city distribution", error=str(e))
        return []


async def _get_top_searched_skills(days: int = 30) -> list[dict]:
    """Get most searched skills."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("searches").select("canonical_skill, paid").gte("created_at", cutoff),
        )

        skills = {}
        for r in rows:
            s = r.get("canonical_skill", "unknown")
            if s and s != "unknown":
                if s not in skills:
                    skills[s] = {"skill": s, "searches": 0, "paid": 0}
                skills[s]["searches"] += 1
                if r.get("paid"):
                    skills[s]["paid"] += 1

        return sorted(skills.values(), key=lambda x: x["searches"], reverse=True)[:15]
    except Exception as e:
        log_error(logger, "Failed to get top searched skills", error=str(e))
        return []


async def _get_stuck_conversations(hours: int = 24) -> list[dict]:
    """Get conversations stuck in non-terminal states."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        terminal_states = ["IDLE", "WORKER_COMPLETE", "EMPLOYER_COMPLETE"]

        rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("conversations").select(
                "phone, user_type, state, updated_at"
            ).lt("updated_at", cutoff),
        )
        stuck = [r for r in rows if r.get("state") not in terminal_states]
        stuck.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        return stuck[:50]
    except Exception as e:
        log_error(logger, "Failed to get stuck conversations", error=str(e))
        return []


async def _get_recent_events(limit: int = 50) -> list[dict]:
    """Get recent analytics events."""
    try:
        result = get_client().table("events").select(
            "phone, event_type, event_data, created_at"
        ).order("created_at", desc=True).limit(limit).execute()
        return result.data or []
    except Exception as e:
        log_error(logger, "Failed to get recent events", error=str(e))
        return []


async def _get_all_conversations(limit: int = 50, offset: int = 0,
                                  state_filter: str = "") -> tuple[list[dict], int]:
    """Get all conversations with optional state filter."""
    try:
        query = get_client().table("conversations").select("*", count="exact")
        if state_filter:
            query = query.eq("state", state_filter)
        query = query.order("updated_at", desc=True).range(offset, offset + limit - 1)
        result = query.execute()
        total = result.count if result.count else 0
        return result.data or [], total
    except Exception as e:
        log_error(logger, "Failed to get conversations", error=str(e))
        return [], 0


# ─── Routes ───────────────────────────────────────────────

@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, username: str = Depends(verify_admin)):
    total_workers = await get_worker_count()
    active_workers = await get_worker_count(active_only=True)
    today_stats = await get_today_search_stats()
    total_revenue = await get_total_revenue()
    recent_searches = await get_recent_searches(limit=10)
    funnel = await _get_funnel_stats(days=7)
    daily_stats = await _get_daily_stats(days=14)
    skill_dist = await _get_skill_distribution()
    top_searched = await _get_top_searched_skills(days=30)

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "total_workers": total_workers,
        "active_workers": active_workers,
        "today_stats": today_stats,
        "total_revenue": total_revenue,
        "recent_searches": recent_searches,
        "funnel": funnel,
        "daily_stats_json": json.dumps(daily_stats),
        "skill_dist": skill_dist[:10],
        "top_searched": top_searched,
    })


@router.get("/workers", response_class=HTMLResponse)
async def workers_page(request: Request, page: int = 1,
                        city: str = "", skill: str = "",
                        message: str = "",
                        username: str = Depends(verify_admin)):
    page = max(1, page)
    per_page = 20
    offset = (page - 1) * per_page
    workers, total = await get_all_workers(
        city=city or None, skill=skill or None,
        limit=per_page, offset=offset,
    )
    total_pages = max(1, math.ceil(total / per_page))
    skill_dist = await _get_skill_distribution()
    city_dist = await _get_city_distribution()

    # Behaviour-based abuse-risk per row; a very low rating with enough
    # volume also escalates the band (bad-actor signal from employers).
    risk = await _get_risk_scores([w["phone"] for w in workers if w.get("phone")])
    for w in workers:
        r = risk.get(w.get("phone"), {"score": 0, "band": "low"})
        cnt = w.get("rating_count") or 0
        if cnt >= 3 and (w.get("rating_sum") or 0) / cnt < 2.0:
            r = {"score": r["score"] + 5,
                 "band": "high" if r["score"] + 5 >= 6 else "medium"}
        w["risk"] = r

    pending_count = await get_pending_approval_count()

    return templates.TemplateResponse("workers.html", {
        "request": request,
        "workers": workers,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "filter_city": city,
        "filter_skill": skill,
        "skill_dist": skill_dist,
        "city_dist": city_dist,
        "pending_count": pending_count,
        "message": message,
    })


@router.post("/workers/toggle", dependencies=[Depends(verify_same_origin)])
async def toggle_worker(phone: str = Form(...), active: str = Form(...),
                         page: int = Form(1), city: str = Form(""),
                         skill: str = Form(""),
                         username: str = Depends(verify_admin)):
    from urllib.parse import urlencode
    params = {"page": max(1, page)}
    if city:
        params["city"] = city
    if skill:
        params["skill"] = skill
    existing = await get_worker_by_phone(phone)
    if not existing or existing.get("name") == "[DELETED]":
        params["message"] = "Cannot toggle deleted or missing worker"
        return RedirectResponse(url=f"/admin/workers?{urlencode(params)}", status_code=303)
    is_active = active.lower() == "true"
    ok = await set_worker_active(phone, is_active)
    if not ok:
        params["message"] = "Update failed — see server logs"
        return RedirectResponse(url=f"/admin/workers?{urlencode(params)}", status_code=303)
    await clear_worker_ping(phone)
    return RedirectResponse(url=f"/admin/workers?{urlencode(params)}", status_code=303)


@router.get("/searches", response_class=HTMLResponse)
async def searches_page(request: Request, page: int = 1,
                         paid: str = "",
                         username: str = Depends(verify_admin)):
    page = max(1, page)
    per_page = 20
    offset = (page - 1) * per_page
    paid_filter = None
    if paid == "true":
        paid_filter = True
    elif paid == "false":
        paid_filter = False

    searches, total = await get_searches(
        paid_only=paid_filter, limit=per_page, offset=offset,
    )
    total_pages = max(1, math.ceil(total / per_page))
    top_searched = await _get_top_searched_skills(days=30)

    return templates.TemplateResponse("searches.html", {
        "request": request,
        "searches": searches,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "filter_paid": paid,
        "top_searched": top_searched,
    })


async def _get_profile_health() -> dict:
    """Fetch all workers (lightweight columns) and bucket by profile score.
    Returns {'bands': {...}, 'total', 'average_score'}."""
    from utils.profile_score import score_band_distribution
    try:
        workers = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("workers").select(
                "name, canonical_skill, skills, area, city, experience_years, "
                "languages, latitude, longitude, photo_url, embedding, is_active"
            ).eq("is_active", True),
        )
        return score_band_distribution(workers)
    except Exception as e:
        log_error(logger, "Failed to get profile health", error=str(e))
        return {"bands": {"poor": 0, "fair": 0, "good": 0, "excellent": 0},
                "total": 0, "average_score": 0}


@router.get("/analytics", response_class=HTMLResponse)
async def analytics_page(request: Request, days: int = 7,
                          username: str = Depends(verify_admin)):
    days = max(1, min(365, days))
    funnel = await _get_funnel_stats(days=days)
    daily_stats = await _get_daily_stats(days=30)
    recent_events = await _get_recent_events(limit=100)
    top_searched = await _get_top_searched_skills(days=30)
    skill_dist = await _get_skill_distribution()
    city_dist = await _get_city_distribution()

    # Phase 3 feature telemetry
    lead_stats = await get_worker_lead_stats(days=days)
    followup_stats = await get_followup_stats(days=max(days, 30))
    profile_health = await _get_profile_health()

    # Taxonomy growth + safety signals
    unmatched_terms = await _get_unmatched_terms(days=max(days, 7))
    zero_result_searches = await _get_zero_result_searches(days=max(days, 7))
    reported_employers = await get_reported_employers(days=30)

    return templates.TemplateResponse("analytics.html", {
        "request": request,
        "funnel": funnel,
        "days": days,
        "daily_stats_json": json.dumps(daily_stats),
        "recent_events": recent_events,
        "top_searched": top_searched,
        "skill_dist": skill_dist,
        "city_dist": city_dist,
        "lead_stats": lead_stats,
        "followup_stats": followup_stats,
        "profile_health": profile_health,
        "unmatched_terms": unmatched_terms,
        "zero_result_searches": zero_result_searches,
        "reported_employers": reported_employers,
    })


@router.get("/conversations", response_class=HTMLResponse)
async def conversations_page(request: Request, page: int = 1,
                               state: str = "",
                               username: str = Depends(verify_admin)):
    page = max(1, page)
    per_page = 30
    offset = (page - 1) * per_page
    conversations, total = await _get_all_conversations(
        limit=per_page, offset=offset, state_filter=state,
    )
    total_pages = max(1, math.ceil(total / per_page))
    stuck = await _get_stuck_conversations(hours=24)

    return templates.TemplateResponse("conversations.html", {
        "request": request,
        "conversations": conversations,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "filter_state": state,
        "stuck_conversations": stuck,
    })


@router.get("/workers/add", response_class=HTMLResponse)
async def workers_add_form(request: Request,
                            error: str = "", success: str = "",
                            username: str = Depends(verify_admin)):
    """
    Render the manual worker-add form. Ops uses this when onboarding
    workers who can't self-register (e.g. door-to-door interviews).
    """
    canonical_keys = get_all_canonical_keys()
    skill_options = [
        {"key": k, "label": get_canonical_display_name(k)}
        for k in canonical_keys
    ]
    skill_options.sort(key=lambda x: x["label"])
    return templates.TemplateResponse("worker_add.html", {
        "request": request,
        "skill_options": skill_options,
        "error": error,
        "success": success,
    })


@router.post("/workers/add", dependencies=[Depends(verify_same_origin)])
async def workers_add_submit(
    request: Request,
    phone: str = Form(...),
    name: str = Form(...),
    canonical_skill: str = Form(...),
    skill_raw: str = Form(""),
    area: str = Form(""),
    city: str = Form(...),
    experience_years: str = Form(""),
    languages: str = Form(""),
    service_radius: str = Form("nearby"),
    gender: str = Form(""),
    username: str = Depends(verify_admin),
):
    """
    Create a new worker from the admin form. Handles:
      - phone normalization (+91... or 91...)
      - duplicate check
      - skill resolution through the taxonomy
      - embedding generation
      - geocoding (best-effort)

    Redirects back to /admin/workers/add with ?error or ?success on completion.
    """
    def _redir(params: dict) -> RedirectResponse:
        from urllib.parse import urlencode
        return RedirectResponse(
            url=f"/admin/workers/add?{urlencode(params)}",
            status_code=303,
        )

    # Normalise phone — may raise if totally malformed.
    try:
        norm_phone = normalise_phone(phone)
    except Exception:
        return _redir({"error": "Invalid phone number format"})
    if not norm_phone:
        return _redir({"error": "Phone number is required"})

    # Duplicate check — prevents clobbering an existing worker row.
    existing = await get_worker_by_phone(norm_phone)
    if existing and existing.get("name") != "[DELETED]":
        return _redir({"error": f"Worker with phone {norm_phone[-4:]} already exists"})

    # Resolve skill to canonical taxonomy key and require a valid taxonomy key.
    canonical_keys = set(get_all_canonical_keys())
    resolved_skill = resolve_skill(canonical_skill) or canonical_skill.strip().lower()
    if not resolved_skill or resolved_skill not in canonical_keys:
        return _redir({"error": "Invalid skill"})

    radius_clean = (service_radius or "nearby").strip().lower()
    if radius_clean not in ("local", "nearby", "city"):
        radius_clean = "nearby"

    gender_clean = (gender or "").strip().lower()
    if gender_clean not in ("male", "female"):
        gender_clean = ""

    name_clean = name.strip()
    if not name_clean:
        return _redir({"error": "Name is required"})

    city_clean = city.strip()
    if not city_clean:
        return _redir({"error": "City is required"})

    # Parse experience (optional)
    exp_int: int | None = None
    if experience_years.strip():
        try:
            exp_int = max(0, min(60, int(experience_years.strip())))
        except ValueError:
            exp_int = None

    # Parse languages — comma separated
    lang_list = [l.strip() for l in languages.split(",") if l.strip()] if languages else []

    now_iso = datetime.now(timezone.utc).isoformat()
    worker_data = {
        "phone": norm_phone,
        "name": name_clean,
        "canonical_skill": resolved_skill,
        "skill_raw": skill_raw.strip() or resolved_skill,
        "skills": [resolved_skill],
        "area": area.strip() or None,
        "city": city_clean,
        "experience_years": exp_int,
        "languages": lang_list,
        "is_active": True,
        "is_verified": False,
        "approval_status": "approved",  # admin-entered = already vetted
        "approved_at": now_iso,
        "service_radius": radius_clean,
    }
    if gender_clean:
        worker_data["gender"] = gender_clean

    if existing and existing.get("name") == "[DELETED]":
        # Reuse the soft-deleted tombstone row instead of hitting UNIQUE(phone).
        from integrations.supabase_client import update_worker
        reset_data = {
            **worker_data,
            "created_at": now_iso,
            "skill_tags": [],
            "gender": gender_clean or None,
            "verification_status": "none",
            "verification_id_url": None,
            "verified_at": None,
            "photo_url": None,
            "voice_intro_url": None,
            "rating_sum": 0,
            "rating_count": 0,
            "last_pinged_at": None,
            "embedding": None,
        }
        created = await update_worker(norm_phone, reset_data)
    else:
        created = await create_worker(worker_data)
    if not created:
        return _redir({"error": "Failed to create worker (see server logs)"})

    # Best-effort embedding generation — failure here shouldn't block
    # the admin flow. The worker will just have a zero-vector until the
    # next update, and the pgvector query will rank them low.
    try:
        embedding = await asyncio.to_thread(
            embed_worker_profile,
            name=name_clean,
            skill=resolved_skill,
            area=area.strip() or None,
            city=city_clean,
            skill_raw=skill_raw.strip() or None,
        )
        await update_worker_embedding(norm_phone, embedding)
    except Exception as e:
        log_error(logger, "Embedding generation failed for manual add",
                  phone=norm_phone, error=str(e))

    # Best-effort geocoding.
    try:
        coords = await geocode(area.strip() or None, city_clean)
        if coords:
            from integrations.supabase_client import update_worker_geo
            await update_worker_geo(norm_phone, coords[0], coords[1], radius_clean)
    except Exception as e:
        log_error(logger, "Geocoding failed for manual add",
                  phone=norm_phone, error=str(e))

    log_info(logger, "Worker manually added via admin",
             phone=norm_phone, skill=resolved_skill, city=city_clean,
             added_by=username)
    return _redir({"success": f"Added {name_clean} ({get_canonical_display_name(resolved_skill)})"})


# ─── Taxonomy Growth Signals ───────────────────────────────────

async def _get_unmatched_terms(days: int = 7, limit: int = 20) -> list[dict]:
    """
    Terms the taxonomy failed to resolve (employer searches + worker
    skill descriptions). The raw material for taxonomy expansion.
    """
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("events").select(
                "event_type, event_data"
            ).in_("event_type",
                  ["search_term_unresolved", "worker_skill_unresolved"]
            ).gte("created_at", cutoff),
        )
        counts: dict = {}
        for r in rows:
            data = r.get("event_data") or {}
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except Exception:
                    data = {}
            term = (data.get("term") or "").strip().lower()
            if not term:
                continue
            entry = counts.setdefault(term, {"term": term, "count": 0,
                                             "source": set()})
            entry["count"] += 1
            entry["source"].add(
                "search" if r["event_type"] == "search_term_unresolved"
                else "worker")
        out = []
        for e in counts.values():
            e["source"] = " + ".join(sorted(e["source"]))
            out.append(e)
        out.sort(key=lambda x: x["count"], reverse=True)
        return out[:limit]
    except Exception as e:
        log_error(logger, "Failed to aggregate unmatched terms", error=str(e))
        return []


async def _get_zero_result_searches(days: int = 7, limit: int = 15) -> list[dict]:
    """Skill+city combos where searches found no workers — recruit here."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("events").select(
                "event_data"
            ).eq("event_type", "employer_no_workers_found"
            ).gte("created_at", cutoff),
        )
        counts: dict = {}
        for r in rows:
            data = r.get("event_data") or {}
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except Exception:
                    data = {}
            key = (data.get("skill") or "?", data.get("city") or "?")
            counts[key] = counts.get(key, 0) + 1
        out = [{"skill": k[0], "city": k[1], "count": v}
               for k, v in counts.items()]
        out.sort(key=lambda x: x["count"], reverse=True)
        return out[:limit]
    except Exception as e:
        log_error(logger, "Failed to aggregate zero-result searches", error=str(e))
        return []


# ─── Abuse-risk scoring ────────────────────────────────────────

_RISK_EVENT_WEIGHTS = {
    "rate_limited": 3,
    "reset_triggered": 1,
    "worker_media_limit_hit": 4,
}


async def _get_risk_scores(phones: list[str], days: int = 30) -> dict:
    """
    Heuristic abuse-risk per phone from recent behaviour signals:
    rate-limit hits, excessive resets, media-spam limit hits.
    Returns {phone: {"score": int, "band": "low"|"medium"|"high"}}.
    """
    scores = {p: 0 for p in phones}
    if not phones:
        return {}
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = await asyncio.to_thread(
            _fetch_all_rows,
            lambda: get_client().table("events").select(
                "phone, event_type"
            ).in_("phone", phones).gte("created_at", cutoff).in_(
                "event_type", list(_RISK_EVENT_WEIGHTS.keys())
            ),
        )
        for r in rows:
            p = r.get("phone")
            w = _RISK_EVENT_WEIGHTS.get(r.get("event_type"), 0)
            if p in scores:
                scores[p] += w
    except Exception as e:
        log_error(logger, "Failed to compute risk scores", error=str(e))

    def band(s: int) -> str:
        if s >= 6:
            return "high"
        if s >= 2:
            return "medium"
        return "low"

    return {p: {"score": s, "band": band(s)} for p, s in scores.items()}


# ─── Worker Approval Queue ─────────────────────────────────────

@router.get("/approvals", response_class=HTMLResponse)
async def approvals_page(request: Request, gender: str = "", city: str = "",
                          skill: str = "", verified: str = "", message: str = "",
                          username: str = Depends(verify_admin)):
    """Pending worker registrations — approve before they enter search."""
    pending = await get_pending_approvals(
        gender=gender or None, city=city or None, skill=skill or None,
        verified_only=(verified == "true"),
    )
    skill_options = sorted(
        ({"key": k, "label": get_canonical_display_name(k)}
         for k in get_all_canonical_keys()),
        key=lambda x: x["label"])
    return templates.TemplateResponse("approvals.html", {
        "request": request,
        "pending": pending,
        "message": message,
        "filter_gender": gender,
        "filter_city": city,
        "filter_skill": skill,
        "filter_verified": verified,
        "skill_options": skill_options,
    })


@router.post("/approvals/decide", dependencies=[Depends(verify_same_origin)])
async def approvals_decide(phone: str = Form(...), decision: str = Form(...),
                            username: str = Depends(verify_admin)):
    """Approve/reject a pending worker; notify them; fulfil notify-me waits."""
    from urllib.parse import urlencode

    if decision not in ("approve", "reject"):
        return RedirectResponse(
            url=f"/admin/approvals?{urlencode({'message': 'Invalid decision'})}",
            status_code=303)
    approved = decision == "approve"
    worker = await get_worker_by_phone(phone)
    if not worker or worker.get("name") == "[DELETED]":
        return RedirectResponse(
            url=f"/admin/approvals?{urlencode({'message': 'Worker deleted or not found'})}",
            status_code=303)
    ok = await set_approval_result(phone, approved)
    if not ok:
        return RedirectResponse(
            url=f"/admin/approvals?{urlencode({'message': 'Update failed — see logs'})}",
            status_code=303)

    # Tell the worker, in their language (best-effort).
    try:
        from integrations.whatsapp import send_message
        from bot.messages import (
            get_message, WORKER_APPROVED_NOTIFY, WORKER_REJECTED_NOTIFY,
        )
        lang = await get_user_language(phone)
        template = WORKER_APPROVED_NOTIFY if approved else WORKER_REJECTED_NOTIFY
        await send_message(phone, get_message(template, lang))
    except Exception as e:
        log_error(logger, "Failed to notify worker of approval result",
                  phone=phone, error=str(e))

    # Now that they're searchable, fulfil any waiting notify-me requests.
    if approved and worker:
        try:
            import asyncio
            from bot.worker_flow import notify_waiting_employers
            skills = worker.get("skills") or [worker.get("canonical_skill")]
            task = asyncio.create_task(notify_waiting_employers(
                phone, skills, worker.get("city") or ""))
            _bg_tasks.add(task)
            task.add_done_callback(_bg_tasks.discard)
        except Exception as e:
            log_error(logger, "Failed to fire notify-me on approval",
                      phone=phone, error=str(e))

    log_info(logger, "Approval decided", phone=phone,
             decision=decision, by=username)
    msg = f"{'Approved' if approved else 'Rejected'} — {phone[-4:]}"
    return RedirectResponse(
        url=f"/admin/approvals?{urlencode({'message': msg})}",
        status_code=303)


@router.post("/workers/request-id", dependencies=[Depends(verify_same_origin)])
async def workers_request_id(phone: str = Form(...),
                              return_to: str = Form("workers"),
                              page: int = Form(1),
                              city: str = Form(""), skill: str = Form(""),
                              gender: str = Form(""), verified: str = Form(""),
                              username: str = Depends(verify_admin)):
    """
    Send the worker an ID-photo request on WhatsApp (same message as the
    VERIFY command) and, if they're in a resting state, move their
    conversation to WORKER_VERIFY_ID so the next image they send lands in
    the verification queue.

    Shared by the Workers list and the Approvals queue — ``return_to``
    ("workers" | "approvals") plus each page's own filters decide where the
    redirect lands, so an admin working through pending approvals doesn't
    get bounced away from that queue after requesting an ID.
    """
    from urllib.parse import urlencode
    from integrations.whatsapp import send_message
    from integrations.supabase_client import get_conversation, upsert_conversation
    from bot.messages import get_message, VERIFY_ASK_ID

    lang = await get_user_language(phone)
    ok = await send_message(phone, get_message(VERIFY_ASK_ID, lang))

    if ok:
        convo = await get_conversation(phone)
        state = (convo or {}).get("state", "IDLE")
        # Don't yank someone out of an active flow — the message still
        # lands and they can send VERIFY themselves when free.
        if state in ("IDLE", "WORKER_COMPLETE", "RETURNING_WORKER_MENU",
                     "EMPLOYER_COMPLETE", "WORKER_MEDIA"):
            existing_td = (convo or {}).get("temp_data")
            if isinstance(existing_td, str):
                try:
                    existing_td = json.loads(existing_td)
                except (json.JSONDecodeError, TypeError):
                    existing_td = {}
            merged_td = dict(existing_td) if isinstance(existing_td, dict) else {}
            merged_td.setdefault("language", lang)
            await upsert_conversation(phone, "WORKER_VERIFY_ID",
                                       merged_td, user_type="worker")
        log_info(logger, "ID request sent", phone=phone, by=username,
                 state_moved=state)

    if return_to == "approvals":
        params = {"city": city, "skill": skill,
                  "message": f"ID request sent — {phone[-4:] if len(phone) >= 4 else phone}"}
        if gender:
            params["gender"] = gender
        if verified:
            params["verified"] = verified
        return RedirectResponse(
            url=f"/admin/approvals?{urlencode(params)}", status_code=303)

    params = {"page": max(1, page), "city": city, "skill": skill}
    return RedirectResponse(
        url=f"/admin/workers?{urlencode(params)}", status_code=303)


@router.get("/verifications", response_class=HTMLResponse)
async def verifications_page(request: Request, message: str = "",
                              username: str = Depends(verify_admin)):
    """ID verification review queue — approve/reject pending workers."""
    pending = await get_pending_verifications(limit=50)
    for w in pending:
        path = w.get("verification_id_url")
        w["id_url"] = await asyncio.to_thread(get_verification_signed_url, path) if path else None
    return templates.TemplateResponse("verifications.html", {
        "request": request,
        "pending": pending,
        "message": message,
    })


@router.post("/verifications/decide", dependencies=[Depends(verify_same_origin)])
async def verifications_decide(phone: str = Form(...),
                                decision: str = Form(...),
                                gender: str = Form(""),
                                username: str = Depends(verify_admin)):
    """Approve or reject a pending verification, then notify the worker."""
    from urllib.parse import urlencode

    if decision not in ("approve", "reject"):
        return RedirectResponse(
            url=f"/admin/verifications?{urlencode({'message': 'Invalid decision'})}",
            status_code=303)
    approved = decision == "approve"
    ok = await set_verification_result(phone, approved, gender=gender or None)
    if not ok:
        return RedirectResponse(
            url=f"/admin/verifications?{urlencode({'message': 'Update failed — see logs'})}",
            status_code=303)

    # Notify the worker on WhatsApp (best-effort) in their chosen language.
    try:
        from integrations.whatsapp import send_message
        from integrations.supabase_client import get_user_language
        from bot.messages import (
            get_message, VERIFY_APPROVED_NOTIFY, VERIFY_REJECTED_NOTIFY,
        )
        template = VERIFY_APPROVED_NOTIFY if approved else VERIFY_REJECTED_NOTIFY
        lang = await get_user_language(phone)
        await send_message(phone, get_message(template, lang))
    except Exception as e:
        log_error(logger, "Failed to notify worker of verification result",
                  phone=phone, error=str(e))

    log_info(logger, "Verification decided", phone=phone,
             decision=decision, by=username)
    msg = f"{'Approved ✅' if approved else 'Rejected ❌'} — {phone[-4:]}"
    return RedirectResponse(
        url=f"/admin/verifications?{urlencode({'message': msg})}",
        status_code=303)


@router.get("/messages", response_class=HTMLResponse)
async def messages_page(request: Request, phone: str = "",
                         username: str = Depends(verify_admin)):
    """
    Conversation replay: the full inbound/outbound message log for one
    phone (last 100). Linked from the conversations browser.
    """
    msgs = []
    norm = normalise_phone(phone) if phone else None
    if norm:
        msgs = await get_messages_for_phone(norm, limit=100)
    return templates.TemplateResponse("messages.html", {
        "request": request,
        "phone": norm or phone,
        "messages": msgs,
    })


@router.get("/api/daily-stats", response_class=JSONResponse)
async def api_daily_stats(days: int = 30,
                           username: str = Depends(verify_admin)):
    """JSON API for chart data."""
    days = max(1, min(365, days))
    stats = await _get_daily_stats(days=days)
    return JSONResponse(stats)
