"""
Supabase client — all database operations for NaukriSaathi.
"""

import json
import re
import uuid
from datetime import datetime, timezone, timedelta
from supabase import create_client, Client
from utils.logger import get_logger, log_info, log_error, log_warning

logger = get_logger("integrations.supabase")

_CANONICAL_SKILL_RE = re.compile(r"^[a-z0-9_]+$")


def _safe_skill_key(skill: str | None) -> str | None:
    """Allow only canonical snake_case skill keys inside PostgREST .or_() filters."""
    cleaned = (skill or "").strip().lower()
    if not cleaned or not _CANONICAL_SKILL_RE.fullmatch(cleaned):
        return None
    return cleaned


def _normalise_admin_skill_filter(skill: str | None) -> str | None:
    """Accept canonical keys or taxonomy aliases (e.g. 'AC Repair', 'House Cleaning') safely."""
    raw = (skill or "").strip()
    if not raw or not re.fullmatch(r"[A-Za-z0-9\s_/-]+", raw):
        return None
    try:
        from intelligence.skills_taxonomy import resolve_skill
        resolved = resolve_skill(raw)
        if resolved:
            safe = _safe_skill_key(resolved)
            if safe:
                return safe
    except Exception:
        pass
    return _safe_skill_key(re.sub(r"\s+", "_", raw.lower()))


def fetch_all_rows(query_factory, page_size: int = 1000, max_rows: int = 50000) -> list[dict]:
    """Page through a PostgREST query builder until exhausted or max_rows hit."""
    rows: list[dict] = []
    offset = 0
    while offset < max_rows:
        end = min(offset + page_size - 1, max_rows - 1)
        result = query_factory().range(offset, end).execute()
        batch = result.data or []
        rows.extend(batch)
        if len(batch) < (end - offset + 1):
            break
        offset += len(batch)
    return rows

_client: Client | None = None


def init_supabase(url: str, key: str) -> Client:
    global _client
    _client = create_client(url, key)
    log_info(logger, "Supabase client initialised", url=url)
    return _client


def get_client() -> Client:
    if _client is None:
        raise RuntimeError("Supabase client not initialised. Call init_supabase() first.")
    return _client


# ─── Conversation State ────────────────────────────────────────

async def get_conversation(phone: str) -> dict | None:
    try:
        result = get_client().table("conversations").select("*").eq("phone", phone).execute()
        if result.data and len(result.data) > 0:
            return result.data[0]
        return None
    except Exception as e:
        log_error(logger, "Failed to get conversation", phone=phone, error=str(e))
        return None


# Terminal states that are always considered fresh regardless of age — the
# returning-user handler takes care of them.
_TERMINAL_STATES = {"IDLE", "WORKER_COMPLETE", "EMPLOYER_COMPLETE"}


async def get_conversation_if_fresh(phone: str, ttl_hours: int = 6) -> dict | None:
    """
    Return the conversation row only if it's "fresh" — updated within
    the last ``ttl_hours``. Stale, non-terminal conversations return None so
    the router treats them as if the user is starting over. Terminal states
    (IDLE, WORKER_COMPLETE, EMPLOYER_COMPLETE) are always returned regardless
    of age; the returning-user logic handles bouncing them to the right menu.

    This prevents users getting stuck mid-flow in a state they've forgotten
    about (e.g. WORKER_DETAILS from yesterday). 6 hours is long enough to
    handle lunch breaks and network drops, short enough that "where was I?"
    never becomes confusing.
    """
    convo = await get_conversation(phone)
    if convo is None:
        return None

    state = convo.get("state", "IDLE")
    if state in _TERMINAL_STATES:
        return convo

    updated_at_raw = convo.get("updated_at")
    if not updated_at_raw:
        # No timestamp — can't judge freshness, don't drop.
        return convo

    try:
        if isinstance(updated_at_raw, str):
            updated_at = datetime.fromisoformat(updated_at_raw.replace("Z", "+00:00"))
        else:
            updated_at = updated_at_raw
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - updated_at
        if age > timedelta(hours=ttl_hours):
            log_info(logger, "Dropping stale conversation",
                     phone=phone, state=state, age_hours=age.total_seconds() / 3600)
            return None
    except Exception as e:
        log_error(logger, "Failed to parse conversation timestamp",
                  phone=phone, error=str(e))
        return convo  # Err on the side of not dropping

    return convo


_VALID_UI_LANGUAGES = {"hindi", "english", "hinglish", "punjabi", "marathi"}


async def get_user_language(phone: str) -> str:
    """
    The user's chosen UI language, read from their conversation row.
    Single source of truth for EVERY outbound notification (digests,
    follow-ups, notify-me, verification results). Falls back to hinglish.
    """
    convo = await get_conversation(phone)
    if not convo:
        return "hinglish"
    raw = convo.get("temp_data")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            raw = {}
    if not isinstance(raw, dict):
        raw = {}
    lang = (raw.get("language") or "hinglish").lower().strip()
    return lang if lang in _VALID_UI_LANGUAGES else "hinglish"


# Sentinel to distinguish "not passed" from "explicitly None"
_UNSET = object()


async def upsert_conversation(phone: str, state: str, temp_data: dict | None = None,
                               user_type: str | None | object = _UNSET) -> bool:
    try:
        data = {
            "phone": phone,
            "state": state,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        if temp_data is not None:
            data["temp_data"] = json.dumps(temp_data) if isinstance(temp_data, dict) else temp_data
        # Include user_type if explicitly passed (even if None — to clear it in DB)
        if user_type is not _UNSET:
            data["user_type"] = user_type
        get_client().table("conversations").upsert(data, on_conflict="phone").execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to upsert conversation", phone=phone, error=str(e))
        return False


async def update_conversation_state(phone: str, state: str, temp_data: dict | None = None) -> bool:
    try:
        data: dict = {
            "state": state,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        if temp_data is not None:
            data["temp_data"] = json.dumps(temp_data) if isinstance(temp_data, dict) else temp_data
        get_client().table("conversations").update(data).eq("phone", phone).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to update conversation state", phone=phone, error=str(e))
        return False


async def delete_conversation(phone: str) -> bool:
    try:
        get_client().table("conversations").delete().eq("phone", phone).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to delete conversation", phone=phone, error=str(e))
        return False


# ─── Workers ───────────────────────────────────────────────────

async def create_worker(worker_data: dict) -> dict | None:
    try:
        worker_data["created_at"] = datetime.now(timezone.utc).isoformat()
        worker_data["updated_at"] = datetime.now(timezone.utc).isoformat()
        result = get_client().table("workers").insert(worker_data).execute()
        if result.data:
            log_info(logger, "Worker created", phone=worker_data.get("phone"))
            return result.data[0]
        return None
    except Exception as e:
        log_error(logger, "Failed to create worker", error=str(e), data=str(worker_data))
        return None


async def get_worker_by_phone(phone: str) -> dict | None:
    try:
        result = get_client().table("workers").select("*").eq("phone", phone).execute()
        if result.data and len(result.data) > 0:
            return result.data[0]
        return None
    except Exception as e:
        log_error(logger, "Failed to get worker", phone=phone, error=str(e))
        return None


async def update_worker(phone: str, updates: dict) -> bool:
    try:
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        get_client().table("workers").update(updates).eq("phone", phone).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to update worker", phone=phone, error=str(e))
        return False


async def update_worker_embedding(phone: str, embedding: list[float]) -> bool:
    try:
        get_client().table("workers").update({
            "embedding": embedding,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }).eq("phone", phone).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to update worker embedding", phone=phone, error=str(e))
        return False


async def update_worker_geo(phone: str, latitude: float, longitude: float,
                             service_radius: str = "nearby") -> bool:
    """Update worker's geo coordinates and service radius."""
    try:
        get_client().table("workers").update({
            "latitude": latitude,
            "longitude": longitude,
            "service_radius": service_radius,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }).eq("phone", phone).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to update worker geo", phone=phone, error=str(e))
        return False


async def set_worker_active(phone: str, active: bool) -> bool:
    return await update_worker(phone, {"is_active": active})


def _storage_path_from_public_url(url: str, bucket: str) -> str | None:
    """
    Derive the object path from a Supabase public URL, e.g.
    https://xxx.supabase.co/storage/v1/object/public/worker-media/photos/91x.jpg?
    → photos/91x.jpg. Returns the input unchanged if it's already a bare
    path, None if it can't be derived.
    """
    if not url:
        return None
    marker = f"/object/public/{bucket}/"
    idx = url.find(marker)
    if idx != -1:
        path = url[idx + len(marker):].split("?")[0]
        return path or None
    # Already a bare storage path (no scheme)?
    if "://" not in url:
        return url
    return None


def _purge_worker_storage(worker: dict) -> None:
    """
    Best-effort removal of a worker's storage objects (photo, voice intro,
    ID document). Called from the delete paths for DPDP right-to-erasure.
    Failures are logged but never block the delete flow.
    """
    media_paths = []
    for field in ("photo_url", "voice_intro_url"):
        path = _storage_path_from_public_url(worker.get(field) or "",
                                             WORKER_MEDIA_BUCKET)
        if path:
            media_paths.append(path)
    if media_paths:
        try:
            get_client().storage.from_(WORKER_MEDIA_BUCKET).remove(media_paths)
            log_info(logger, "Worker media purged from storage",
                     phone=worker.get("phone"), count=len(media_paths))
        except Exception as e:
            log_error(logger, "Failed to purge worker media",
                      phone=worker.get("phone"), error=str(e))

    id_path = _storage_path_from_public_url(
        worker.get("verification_id_url") or "", VERIFICATION_BUCKET)
    if id_path:
        try:
            get_client().storage.from_(VERIFICATION_BUCKET).remove([id_path])
            log_info(logger, "Verification ID purged from storage",
                     phone=worker.get("phone"))
        except Exception as e:
            log_error(logger, "Failed to purge verification ID",
                      phone=worker.get("phone"), error=str(e))


# Column resets applied on erasure so no stale PII, queue membership, or
# trust/rating state remains if the same phone ever re-registers later.
_ERASURE_COLUMNS = {
    "photo_url": None,
    "voice_intro_url": None,
    "verification_id_url": None,
    "verification_status": "none",
    "is_verified": False,
    "verified_at": None,
    "approval_status": "rejected",
    "approved_at": None,
    "rating_sum": 0,
    "rating_count": 0,
    "service_radius": "nearby",
    "area": None,
    "city": "",
    "skill_raw": None,
    "skills": [],
    "skill_tags": [],
    "languages": [],
    "gender": None,
    "experience_years": None,
    "latitude": None,
    "longitude": None,
    "embedding": None,
    "last_pinged_at": None,
}


async def get_workers_by_phones(phones: list[str]) -> dict[str, dict]:
    """Batch-fetch worker rows keyed by phone number."""
    unique = [p for p in dict.fromkeys(phones) if p]
    if not unique:
        return {}
    try:
        result = get_client().table("workers").select("*").in_("phone", unique).execute()
        return {r["phone"]: r for r in (result.data or []) if r.get("phone")}
    except Exception as e:
        log_error(logger, "Failed to batch-fetch workers", error=str(e))
        return {}


async def _anonymize_worker_records(phone: str) -> None:
    """
    Anonymize secondary tables on worker deletion so analytics and safety
    strike history remain intact without retaining the user's phone number.
    Uses a random per-erasure token (not reversible from phone numbers and
    collision-free if the same phone re-registers and deletes again).
    Never modifies employer_reports.employer_phone so 3-strike blocks hold.
    """
    anon = f"deleted_{uuid.uuid4().hex[:12]}"
    client = get_client()
    for table, col, payload in (
        ("messages", "phone", {"phone": anon, "content": "[deleted]"}),
        ("worker_leads", "worker_phone", {"worker_phone": anon}),
        ("ratings", "worker_phone", {"worker_phone": anon}),
        ("employer_reports", "worker_phone", {"worker_phone": anon, "reason": None}),
        ("events", "phone", {"phone": anon}),
    ):
        try:
            client.table(table).update(payload).eq(col, phone).execute()
        except Exception as e:
            log_error(logger, "Failed to anonymize worker records",
                      table=table, error=str(e))
    try:
        client.table("whatsapp_lids").delete().eq("phone", phone).execute()
    except Exception as e:
        log_error(logger, "Failed to delete WhatsApp LID on erasure", error=str(e))


async def soft_delete_worker(phone: str) -> bool:
    worker = await get_worker_by_phone(phone)
    if worker:
        await _asyncio.to_thread(_purge_worker_storage, worker)
    ok = await update_worker(phone, {
        "is_active": False, "name": "[DELETED]", **_ERASURE_COLUMNS,
    })
    if ok:
        await _anonymize_worker_records(phone)
    return ok


async def delete_worker_by_phone(phone: str) -> bool:
    try:
        worker = await get_worker_by_phone(phone)
        if worker:
            await _asyncio.to_thread(_purge_worker_storage, worker)
        get_client().table("workers").delete().eq("phone", phone).execute()
        await _anonymize_worker_records(phone)
        return True
    except Exception as e:
        log_error(logger, "Failed to delete worker", phone=phone, error=str(e))
        return False


async def search_workers(canonical_skill: str, city: str, area: str | None = None,
                          embedding: list[float] | None = None,
                          limit: int = 5,
                          similarity_threshold: float = 0.65,
                          preferred_language: str | None = None,
                          preferred_gender: str | None = None,
                          verified_only: bool = False,
                          exclude_worker_ids: list | None = None) -> list[dict]:
    """
    Search for matching workers. Uses pgvector similarity if embedding provided,
    otherwise falls back to skill + city filter.
    Applies gender, verified_only, exclude_ids, and case-insensitive language
    filters BEFORE LIMIT so matches aren't crowded out.
    """
    exclude_ids = [str(i) for i in (exclude_worker_ids or []) if i]
    norm_gender = preferred_gender.lower().strip() if preferred_gender else None
    norm_lang = preferred_language.lower().strip() if preferred_language else None

    def _apply_table_filters(rows: list[dict]) -> list[dict]:
        out = rows
        if norm_lang:
            out = [
                r for r in out
                if any(
                    isinstance(l, str) and l.lower().strip() == norm_lang
                    for l in (r.get("languages") or [])
                )
            ]
        if exclude_ids:
            excl = set(exclude_ids)
            out = [r for r in out if str(r.get("id")) not in excl]
        if verified_only:
            out = [r for r in out if r.get("verification_status") == "verified"]
        if norm_gender:
            out = [r for r in out if (r.get("gender") or "").lower() == norm_gender]
        return out[:limit]

    try:
        if embedding:
            rpc_params = {
                "query_embedding": embedding,
                "match_skill": canonical_skill,
                "match_city": city,
                "match_limit": limit,
                "match_threshold": similarity_threshold,
                "match_language": preferred_language or None,
                "match_gender": norm_gender,
                "match_verified_only": bool(verified_only),
                "exclude_ids": exclude_ids or None,
            }
            result = get_client().rpc("match_workers", rpc_params).execute()
            if result.data is not None:
                return result.data

        # Fallback: standard query with multi-skill support
        safe_skill = _safe_skill_key(canonical_skill)
        if not safe_skill:
            log_warning(logger, "Rejected unsafe skill filter key", skill=canonical_skill)
            return []

        fetch_limit = max(limit * 4, 50) if norm_lang else limit

        query = get_client().table("workers").select("*").eq(
            "is_active", True).eq("approval_status", "approved")

        # Match on canonical_skill OR in skills array
        query = query.or_(
            f"canonical_skill.eq.{safe_skill},skills.cs.{{{safe_skill}}}"
        )
        query = query.ilike("city", f"%{city}%")

        if area:
            query = query.ilike("area", f"%{area}%")
        if norm_gender:
            query = query.ilike("gender", norm_gender)
        if verified_only:
            query = query.eq("verification_status", "verified")
        if exclude_ids:
            query = query.not_.in_("id", exclude_ids)

        result = query.limit(fetch_limit).execute()
        return _apply_table_filters(result.data or [])
    except Exception as e:
        log_error(logger, "Worker search failed, trying fallback",
                  skill=canonical_skill, city=city, error=str(e))
        try:
            safe_skill = _safe_skill_key(canonical_skill)
            if not safe_skill:
                return []
            fetch_limit = max(limit * 4, 50) if (norm_lang or exclude_ids) else limit
            query = get_client().table("workers").select("*").eq(
                "is_active", True
            ).eq("approval_status", "approved").or_(
                f"canonical_skill.eq.{safe_skill},skills.cs.{{{safe_skill}}}"
            ).ilike("city", f"%{city}%")
            if norm_gender:
                query = query.ilike("gender", norm_gender)
            if verified_only:
                query = query.eq("verification_status", "verified")
            result = query.limit(fetch_limit).execute()
            return _apply_table_filters(result.data or [])
        except Exception as e2:
            log_error(logger, "Worker search fallback also failed", error=str(e2))
            return []


async def get_workers_needing_ping(days: int = 14) -> list[dict]:
    """Approved, active, non-deleted workers inactive for ``days``+ and not yet pinged."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        return fetch_all_rows(
            lambda: get_client().table("workers").select("*").eq(
                "is_active", True
            ).eq("approval_status", "approved").neq(
                "name", "[DELETED]"
            ).is_("last_pinged_at", "null").lt("updated_at", cutoff)
        )
    except Exception as e:
        log_error(logger, "Failed to get workers for ping", error=str(e))
        return []


async def get_workers_to_autopause(grace_days: int = 3) -> list[dict]:
    """Active workers pinged ``grace_days``+ days ago who have not replied/resumed."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=grace_days)).isoformat()
        return fetch_all_rows(
            lambda: get_client().table("workers").select("*").eq(
                "is_active", True
            ).eq("approval_status", "approved").neq(
                "name", "[DELETED]"
            ).not_.is_("last_pinged_at", "null").lt("last_pinged_at", cutoff)
        )
    except Exception as e:
        log_error(logger, "Failed to get workers to auto-pause", error=str(e))
        return []


async def mark_worker_pinged(phone: str) -> bool:
    """Record when an inactivity ping was sent (without bumping updated_at)."""
    try:
        get_client().table("workers").update({
            "last_pinged_at": datetime.now(timezone.utc).isoformat(),
        }).eq("phone", phone).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to mark worker pinged", phone=phone, error=str(e))
        return False


async def clear_worker_ping(phone: str) -> bool:
    """Clear last_pinged_at when a worker responds or updates their profile."""
    try:
        get_client().table("workers").update({
            "last_pinged_at": None,
        }).eq("phone", phone).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to clear worker ping", phone=phone, error=str(e))
        return False


async def get_all_workers(city: str | None = None, skill: str | None = None,
                           limit: int = 20, offset: int = 0) -> tuple[list[dict], int]:
    try:
        query = get_client().table("workers").select("*", count="exact")
        if city:
            query = query.ilike("city", f"%{city}%")
        if skill:
            safe_skill = _normalise_admin_skill_filter(skill)
            if not safe_skill:
                log_warning(logger, "Rejected unsafe admin skill filter", skill=skill)
                return [], 0
            query = query.or_(
                f"canonical_skill.eq.{safe_skill},skills.cs.{{{safe_skill}}}"
            )
        query = query.order("created_at", desc=True).range(offset, offset + limit - 1)
        result = query.execute()
        total = result.count if result.count else 0
        return result.data or [], total
    except Exception as e:
        log_error(logger, "Failed to get all workers", error=str(e))
        return [], 0


async def get_worker_count(active_only: bool = False) -> int:
    try:
        query = get_client().table("workers").select("id", count="exact")
        if active_only:
            query = query.eq("is_active", True)
        result = query.execute()
        return result.count if result.count else 0
    except Exception as e:
        log_error(logger, "Failed to get worker count", error=str(e))
        return 0


# ─── Searches ─────────────────────────────────────────────────

async def create_search(search_data: dict) -> dict | None:
    try:
        search_data["created_at"] = datetime.now(timezone.utc).isoformat()
        result = get_client().table("searches").insert(search_data).execute()
        if result.data:
            return result.data[0]
        return None
    except Exception as e:
        log_error(logger, "Failed to create search", error=str(e))
        return None


async def get_search(search_id: str) -> dict | None:
    try:
        result = get_client().table("searches").select("*").eq("id", search_id).execute()
        if result.data and len(result.data) > 0:
            return result.data[0]
        return None
    except Exception as e:
        log_error(logger, "Failed to get search", search_id=search_id, error=str(e))
        return None


async def update_search(search_id: str, updates: dict) -> bool:
    try:
        get_client().table("searches").update(updates).eq("id", search_id).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to update search", search_id=search_id, error=str(e))
        return False


async def get_recent_employer_searches(employer_phone: str, limit: int = 3) -> list[dict]:
    """Get recent paid/waived searches by employer phone, most recent first."""
    try:
        result = get_client().table("searches").select("*").eq(
            "employer_phone", employer_phone
        ).or_("paid.eq.true,waived.eq.true").order(
            "created_at", desc=True
        ).limit(limit).execute()
        return result.data or []
    except Exception as e:
        log_error(logger, "Failed to get employer search history",
                  phone=employer_phone, error=str(e))
        return []


async def get_searches(paid_only: bool | None = None, limit: int = 20,
                        offset: int = 0) -> tuple[list[dict], int]:
    try:
        query = get_client().table("searches").select("*", count="exact")
        if paid_only is True:
            query = query.eq("paid", True)
        elif paid_only is False:
            query = query.eq("paid", False)
        query = query.order("created_at", desc=True).range(offset, offset + limit - 1)
        result = query.execute()
        total = result.count if result.count else 0
        return result.data or [], total
    except Exception as e:
        log_error(logger, "Failed to get searches", error=str(e))
        return [], 0


async def get_today_search_stats() -> dict:
    try:
        today_start = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        ).isoformat()
        rows = fetch_all_rows(
            lambda: get_client().table("searches").select(
                "id, paid, waived, amount_paise"
            ).gte("created_at", today_start)
        )
        total_searches = len(rows)
        paid_searches = [r for r in rows if r.get("paid")]
        today_revenue = sum(int(r.get("amount_paise") or 0) for r in paid_searches)
        return {
            "total_searches_today": total_searches,
            "paid_searches_today": len(paid_searches),
            "revenue_today_paise": today_revenue,
        }
    except Exception as e:
        log_error(logger, "Failed to get today stats", error=str(e))
        return {"total_searches_today": 0, "paid_searches_today": 0, "revenue_today_paise": 0}


async def get_total_revenue() -> int:
    try:
        rows = fetch_all_rows(
            lambda: get_client().table("searches").select("amount_paise").eq("paid", True)
        )
        return sum(int(r.get("amount_paise") or 0) for r in rows)
    except Exception as e:
        log_error(logger, "Failed to get total revenue", error=str(e))
        return 0


async def get_recent_searches(limit: int = 10) -> list[dict]:
    try:
        result = get_client().table("searches").select("*").order(
            "created_at", desc=True
        ).limit(limit).execute()
        return result.data or []
    except Exception as e:
        log_error(logger, "Failed to get recent searches", error=str(e))
        return []


# ─── Worker Leads (Daily Digest) ─────────────────────────────

async def create_worker_leads(leads: list[dict]) -> int:
    """
    Bulk-insert worker lead rows — one per (worker, search) pair when
    an employer search is delivered. Returns the number of rows inserted.
    Failures are logged but never raise — lead creation must not block
    the main delivery flow.
    """
    if not leads:
        return 0
    try:
        now = datetime.now(timezone.utc).isoformat()
        payload = []
        for lead in leads:
            row = dict(lead)
            row.setdefault("status", "delivered")
            row["created_at"] = now
            payload.append(row)
        result = get_client().table("worker_leads").insert(payload).execute()
        inserted = len(result.data or [])
        log_info(logger, "Worker leads created", count=inserted)
        return inserted
    except Exception as e:
        log_error(logger, "Failed to create worker leads", error=str(e))
        return 0


async def get_pending_worker_leads(hours: int = 168) -> list[dict]:
    """
    Return worker leads with status='delivered' created in the last
    ``hours`` hours (default 7d so a missed daily cron doesn't orphan leads).
    Ordered by worker_phone so the digest job can group contiguously.
    """
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        return fetch_all_rows(
            lambda: get_client().table("worker_leads").select("*").eq(
                "status", "delivered"
            ).gte("created_at", cutoff).order("worker_phone")
        )
    except Exception as e:
        log_error(logger, "Failed to fetch pending worker leads", error=str(e))
        return []


async def mark_leads_notified(lead_ids: list[str]) -> bool:
    """Mark the given lead IDs as notified. Used by the digest job."""
    if not lead_ids:
        return True
    try:
        get_client().table("worker_leads").update({
            "status": "notified",
            "notified_at": datetime.now(timezone.utc).isoformat(),
        }).in_("id", lead_ids).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to mark leads notified", error=str(e))
        return False


async def mark_leads_skipped(lead_ids: list[str]) -> bool:
    """Mark leads for paused/unapproved workers as skipped so analytics stay clean."""
    if not lead_ids:
        return True
    try:
        get_client().table("worker_leads").update({
            "status": "skipped",
        }).in_("id", lead_ids).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to mark leads skipped", error=str(e))
        return False


async def mark_leads_failed(lead_ids: list[str]) -> bool:
    """Mark leads as failed (e.g. WhatsApp send failure)."""
    if not lead_ids:
        return True
    try:
        get_client().table("worker_leads").update({
            "status": "failed",
        }).in_("id", lead_ids).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to mark leads failed", error=str(e))
        return False


async def get_worker_lead_stats(days: int = 7) -> dict:
    """
    Aggregate worker lead stats for admin dashboard:
    { total, delivered, notified, failed, skipped, unique_workers }
    """
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = fetch_all_rows(
            lambda: get_client().table("worker_leads").select(
                "id, status, worker_phone"
            ).gte("created_at", cutoff)
        )
        total = len(rows)
        by_status = {"delivered": 0, "notified": 0, "failed": 0, "skipped": 0}
        unique = set()
        for r in rows:
            s = r.get("status", "delivered")
            by_status[s] = by_status.get(s, 0) + 1
            if r.get("worker_phone"):
                unique.add(r["worker_phone"])
        return {
            "total": total,
            "delivered": by_status.get("delivered", 0),
            "notified": by_status.get("notified", 0),
            "failed": by_status.get("failed", 0),
            "skipped": by_status.get("skipped", 0),
            "unique_workers": len(unique),
        }
    except Exception as e:
        log_error(logger, "Failed to get worker lead stats", error=str(e))
        return {"total": 0, "delivered": 0, "notified": 0, "failed": 0, "skipped": 0, "unique_workers": 0}


# ─── Employer Follow-Up (24h check-in) ───────────────────────

async def get_searches_needing_followup(min_hours: int = 22,
                                         max_hours: int = 48) -> list[dict]:
    """
    Return paid searches with delivered results aged between ``min_hours``
    and ``max_hours`` that haven't had a follow-up sent yet.
    """
    try:
        now = datetime.now(timezone.utc)
        upper = (now - timedelta(hours=min_hours)).isoformat()
        lower = (now - timedelta(hours=max_hours)).isoformat()
        return fetch_all_rows(
            lambda: get_client().table("searches").select("*").eq(
                "paid", True
            ).gt("results_sent", 0).is_("followup_sent", "null").gte(
                "created_at", lower
            ).lte("created_at", upper)
        )
    except Exception as e:
        log_error(logger, "Failed to fetch searches needing followup", error=str(e))
        return []


async def mark_search_followup(search_id: str, status: str) -> bool:
    """
    Record follow-up state on a search row.
    Valid statuses: 'asked' | 'positive' | 'retry' | 'no_reply' |
    'pending_notify' | 'notified' (notify-me request fulfilled).
    """
    try:
        get_client().table("searches").update({
            "followup_sent": status,
            "followup_sent_at": datetime.now(timezone.utc).isoformat(),
        }).eq("id", search_id).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to mark search followup", search_id=search_id, error=str(e))
        return False


async def get_followup_stats(days: int = 30) -> dict:
    """Aggregate follow-up outcomes for admin dashboard."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = fetch_all_rows(
            lambda: get_client().table("searches").select(
                "followup_sent"
            ).gte("created_at", cutoff).not_.is_(
                "followup_sent", "null"
            )
        )
        counts: dict = {"asked": 0, "positive": 0, "retry": 0, "no_reply": 0,
                        "pending_notify": 0}
        for r in rows:
            s = r.get("followup_sent")
            if s:
                counts[s] = counts.get(s, 0) + 1
        counts["total"] = len(rows)
        return counts
    except Exception as e:
        log_error(logger, "Failed to get followup stats", error=str(e))
        return {"total": 0, "asked": 0, "positive": 0, "retry": 0,
                "no_reply": 0, "pending_notify": 0}


# ─── Payments ─────────────────────────────────────────────────

async def create_payment(payment_data: dict) -> dict | None:
    try:
        payment_data["created_at"] = datetime.now(timezone.utc).isoformat()
        result = get_client().table("payments").insert(payment_data).execute()
        if result.data:
            return result.data[0]
        return None
    except Exception as e:
        log_error(logger, "Failed to create payment", error=str(e))
        return None


async def update_payment_status(razorpay_id: str, status: str) -> bool:
    try:
        get_client().table("payments").update(
            {"status": status}
        ).eq("razorpay_id", razorpay_id).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to update payment status", razorpay_id=razorpay_id, error=str(e))
        return False


async def get_payment_by_razorpay_id(razorpay_id: str) -> dict | None:
    try:
        result = get_client().table("payments").select("*").eq("razorpay_id", razorpay_id).execute()
        if result.data and len(result.data) > 0:
            return result.data[0]
        return None
    except Exception as e:
        log_error(logger, "Failed to get payment", razorpay_id=razorpay_id, error=str(e))
        return None


# ─── Storage (worker media + verification IDs) ────────────────

WORKER_MEDIA_BUCKET = "worker-media"
VERIFICATION_BUCKET = "verification-ids"


def upload_worker_media(path: str, data: bytes, content_type: str) -> str | None:
    """
    Upload photo/voice bytes to the PUBLIC worker-media bucket.
    Returns the public URL, or None on failure.
    """
    try:
        storage = get_client().storage.from_(WORKER_MEDIA_BUCKET)
        storage.upload(path, data, {"content-type": content_type, "upsert": "true"})
        url = storage.get_public_url(path)
        log_info(logger, "Worker media uploaded", path=path, size=len(data))
        return url
    except Exception as e:
        log_error(logger, "Worker media upload failed", path=path, error=str(e))
        return None


def upload_verification_id(path: str, data: bytes, content_type: str) -> str | None:
    """
    Upload an ID document to the PRIVATE verification-ids bucket.
    Returns the storage path (NOT a public URL — admin views via signed URL).
    """
    try:
        storage = get_client().storage.from_(VERIFICATION_BUCKET)
        storage.upload(path, data, {"content-type": content_type, "upsert": "true"})
        log_info(logger, "Verification ID uploaded", path=path, size=len(data))
        return path
    except Exception as e:
        log_error(logger, "Verification ID upload failed", path=path, error=str(e))
        return None


def delete_media_object(url_or_path: str, bucket: str = WORKER_MEDIA_BUCKET) -> None:
    """
    Best-effort removal of a single storage object, given either a public
    URL or a bare path. Used when a worker replaces their photo / voice
    intro so the old object doesn't linger. Never raises.
    """
    path = _storage_path_from_public_url(url_or_path or "", bucket)
    if not path:
        return
    try:
        get_client().storage.from_(bucket).remove([path])
        log_info(logger, "Replaced media object removed", path=path)
    except Exception as e:
        log_error(logger, "Failed to remove replaced media object",
                  path=path, error=str(e))


def get_verification_signed_url(path: str, expires_in: int = 3600) -> str | None:
    """Signed URL so the admin dashboard can view a private ID document."""
    try:
        result = get_client().storage.from_(VERIFICATION_BUCKET).create_signed_url(
            path, expires_in)
        return result.get("signedURL") or result.get("signedUrl")
    except Exception as e:
        log_error(logger, "Failed to create signed URL", path=path, error=str(e))
        return None


# ─── Verification ─────────────────────────────────────────────

async def set_verification_pending(phone: str, id_path: str) -> bool:
    return await update_worker(phone, {
        "verification_status": "pending",
        "verification_id_url": id_path,
    })


async def set_verification_result(phone: str, approved: bool,
                                   gender: str | None = None) -> bool:
    """Admin decision. On approve also sets is_verified + verified_at."""
    updates: dict = {
        "verification_status": "verified" if approved else "rejected",
        "is_verified": approved,
    }
    if approved:
        updates["verified_at"] = datetime.now(timezone.utc).isoformat()
    if gender in ("male", "female"):
        updates["gender"] = gender
    return await update_worker(phone, updates)


async def get_pending_verifications(limit: int = 50) -> list[dict]:
    try:
        result = get_client().table("workers").select(
            "id, phone, name, canonical_skill, area, city, gender, "
            "verification_status, verification_id_url, created_at"
        ).eq("verification_status", "pending").order(
            "updated_at", desc=False
        ).limit(limit).execute()
        return result.data or []
    except Exception as e:
        log_error(logger, "Failed to get pending verifications", error=str(e))
        return []


async def get_pending_verification_count() -> int:
    try:
        result = get_client().table("workers").select(
            "id", count="exact"
        ).eq("verification_status", "pending").execute()
        return result.count or 0
    except Exception as e:
        log_error(logger, "Failed to count pending verifications", error=str(e))
        return 0


# ─── Message Log ──────────────────────────────────────────────

import asyncio as _asyncio
_bg_log_tasks: set[_asyncio.Task] = set()


async def _insert_message(phone: str, direction: str, content: str,
                           msg_type: str) -> None:
    try:
        if _client is None:
            return  # scripts that never init Supabase (e.g. watchdog alerts)
        _client.table("messages").insert({
            "phone": phone,
            "direction": direction,
            "msg_type": msg_type,
            "content": (content or "")[:2000],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
    except Exception as e:
        log_error(logger, "Failed to log message", direction=direction,
                  error=str(e))


def log_message_bg(phone: str, direction: str, content: str,
                    msg_type: str = "text") -> None:
    """
    Fire-and-forget message logging — same pattern as analytics.track.
    Never raises, never blocks the send/receive path, silently skips when
    no running event loop or no Supabase client is available.
    """
    coro = _insert_message(phone, direction, content, msg_type)
    try:
        loop = _asyncio.get_running_loop()
        task = loop.create_task(coro)
        _bg_log_tasks.add(task)
        task.add_done_callback(_bg_log_tasks.discard)
    except RuntimeError:
        coro.close()


async def get_messages_for_phone(phone: str, limit: int = 100) -> list[dict]:
    """Most recent messages for a phone, oldest→newest, for admin replay."""
    try:
        result = get_client().table("messages").select("*").eq(
            "phone", phone
        ).order("created_at", desc=True).limit(limit).execute()
        rows = result.data or []
        rows.reverse()
        return rows
    except Exception as e:
        log_error(logger, "Failed to fetch messages", phone=phone, error=str(e))
        return []


async def prune_old_messages(days: int = 90) -> None:
    """Retention: delete message-log rows older than ``days``."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        get_client().table("messages").delete().lt("created_at", cutoff).execute()
        log_info(logger, "Old messages pruned", older_than_days=days)
    except Exception as e:
        log_error(logger, "Failed to prune messages", error=str(e))


# ─── Employer Reports (worker-side REPORT) ────────────────────

async def create_employer_report(worker_phone: str, employer_phone: str,
                                  skill: str | None = None,
                                  reason: str | None = None) -> bool:
    """
    Insert a report row. The UNIQUE(worker, employer, day) constraint makes
    repeat same-day reports no-ops (treated as success). Genuine DB errors
    return False so outages aren't masked.
    """
    try:
        get_client().table("employer_reports").insert({
            "worker_phone": worker_phone,
            "employer_phone": employer_phone,
            "skill": skill,
            "reason": (reason or "")[:500] or None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
        return True
    except Exception as e:
        err_text = str(e).lower()
        if "23505" in err_text or "duplicate key" in err_text or "unique constraint" in err_text:
            log_info(logger, "Duplicate same-day employer report ignored",
                     employer=employer_phone)
            return True
        log_error(logger, "Employer report insert failed",
                  employer=employer_phone, error=str(e))
        return False


async def get_employer_report_count(employer_phone: str, days: int = 90) -> int:
    """Distinct reporting workers in the window — 3 workers = block."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        result = get_client().table("employer_reports").select(
            "worker_phone"
        ).eq("employer_phone", employer_phone).gte("created_at", cutoff).execute()
        return len({r["worker_phone"] for r in (result.data or [])})
    except Exception as e:
        log_error(logger, "Failed to count employer reports",
                  employer=employer_phone, error=str(e))
        return 0


async def get_recent_lead_employers(worker_phone: str, limit: int = 5,
                                     days: int = 30) -> list[dict]:
    """
    Distinct employers who received this worker's contact recently — the
    candidates for the REPORT picker. Most recent first.
    """
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        result = get_client().table("worker_leads").select(
            "employer_phone, skill, created_at"
        ).eq("worker_phone", worker_phone).gte(
            "created_at", cutoff
        ).order("created_at", desc=True).limit(50).execute()
        seen: set = set()
        out: list[dict] = []
        for r in (result.data or []):
            ep = r.get("employer_phone")
            if not ep or ep in seen:
                continue
            seen.add(ep)
            out.append(r)
            if len(out) >= limit:
                break
        return out
    except Exception as e:
        log_error(logger, "Failed to fetch lead employers",
                  worker=worker_phone, error=str(e))
        return []


async def get_reported_employers(days: int = 30) -> list[dict]:
    """Aggregate report counts per employer for the admin analytics page."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        rows = fetch_all_rows(
            lambda: get_client().table("employer_reports").select(
                "employer_phone, worker_phone, reason, created_at"
            ).gte("created_at", cutoff)
        )
        agg: dict = {}
        for r in rows:
            ep = r.get("employer_phone")
            if not ep:
                continue
            entry = agg.setdefault(ep, {"employer_phone": ep, "reports": 0,
                                        "workers": set(), "last_reason": None})
            entry["reports"] += 1
            entry["workers"].add(r.get("worker_phone"))
            if r.get("reason"):
                entry["last_reason"] = r["reason"]
        out = []
        for e in agg.values():
            e["unique_workers"] = len(e.pop("workers"))
            e["blocked"] = e["unique_workers"] >= 3
            out.append(e)
        out.sort(key=lambda x: x["unique_workers"], reverse=True)
        return out
    except Exception as e:
        log_error(logger, "Failed to aggregate reported employers", error=str(e))
        return []


# ─── Worker Approval (admin review gate) ──────────────────────

async def get_pending_approvals(gender: str | None = None,
                                 city: str | None = None,
                                 skill: str | None = None,
                                 verified_only: bool = False,
                                 limit: int = 100) -> list[dict]:
    """Pending worker registrations for the admin approval queue."""
    try:
        query = get_client().table("workers").select(
            "id, phone, name, canonical_skill, skills, skill_raw, area, city, "
            "gender, languages, experience_years, verification_status, "
            "photo_url, voice_intro_url, created_at"
        ).eq("approval_status", "pending")
        if gender in ("male", "female"):
            query = query.eq("gender", gender)
        if city:
            query = query.ilike("city", f"%{city}%")
        if skill:
            safe_skill = _normalise_admin_skill_filter(skill)
            if not safe_skill:
                log_warning(logger, "Rejected unsafe approval skill filter", skill=skill)
                return []
            query = query.or_(
                f"canonical_skill.eq.{safe_skill},skills.cs.{{{safe_skill}}}"
            )
        if verified_only:
            query = query.eq("verification_status", "verified")
        result = query.order("created_at", desc=False).limit(limit).execute()
        return result.data or []
    except Exception as e:
        log_error(logger, "Failed to get pending approvals", error=str(e))
        return []


async def get_pending_approval_count() -> int:
    try:
        result = get_client().table("workers").select(
            "id", count="exact"
        ).eq("approval_status", "pending").execute()
        return result.count or 0
    except Exception as e:
        log_error(logger, "Failed to count pending approvals", error=str(e))
        return 0


async def set_approval_result(phone: str, approved: bool) -> bool:
    updates: dict = {
        "approval_status": "approved" if approved else "rejected",
    }
    if approved:
        updates["approved_at"] = datetime.now(timezone.utc).isoformat()
    return await update_worker(phone, updates)


# ─── Ratings ──────────────────────────────────────────────────

async def create_rating(search_id: str | None, employer_phone: str,
                         worker_id: str | None, worker_phone: str,
                         rating: int) -> bool:
    """
    Insert a rating and bump the worker's denormalised aggregates.
    Duplicate (same search+employer+worker) inserts fail the UNIQUE
    constraint — we treat that as already-rated and skip the aggregate bump.
    """
    try:
        get_client().table("ratings").insert({
            "search_id": search_id or None,
            "employer_phone": employer_phone,
            "worker_id": worker_id or None,
            "worker_phone": worker_phone,
            "rating": rating,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
    except Exception as e:
        log_error(logger, "Failed to create rating (possibly duplicate)",
                  worker=worker_phone, error=str(e))
        return False

    # Atomic aggregate bump via SQL RPC (single UPDATE).
    try:
        get_client().rpc("increment_worker_rating", {
            "p_worker_phone": worker_phone,
            "p_rating": rating,
        }).execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to bump rating aggregates",
                  worker=worker_phone, error=str(e))
        return False


# ─── Notify-Me Fulfillment ────────────────────────────────────

async def get_pending_notify_searches(skills: list[str], city: str,
                                       max_age_days: int = 30) -> list[dict]:
    """
    Searches where an employer asked to be notified when a matching worker
    joins: followup_sent='pending_notify', skill in the new worker's skill
    set, same city, not older than max_age_days.
    """
    if not skills or not city:
        return []
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).isoformat()
        result = get_client().table("searches").select("*").eq(
            "followup_sent", "pending_notify"
        ).in_("canonical_skill", skills).ilike(
            "city", f"%{city}%"
        ).gte("created_at", cutoff).execute()
        return result.data or []
    except Exception as e:
        log_error(logger, "Failed to fetch pending notify searches", error=str(e))
        return []


# ─── WhatsApp LID Mapping (Evolution API fallback) ────────────

async def get_whatsapp_lid(phone: str) -> str | None:
    """Return the persisted @lid JID for a normalised phone, or None."""
    if not phone or _client is None:
        return None
    try:
        result = _client.table("whatsapp_lids").select("lid").eq(
            "phone", phone
        ).limit(1).execute()
        if result.data:
            lid = (result.data[0].get("lid") or "").strip()
            return lid if lid.endswith("@lid") else None
        return None
    except Exception as e:
        log_error(logger, "Failed to get WhatsApp LID", phone=phone, error=str(e))
        return None


async def upsert_whatsapp_lid(phone: str, lid: str) -> bool:
    """Persist a phone -> @lid mapping (used as fallback across restarts)."""
    if not phone or not lid or not lid.endswith("@lid") or _client is None:
        return False
    try:
        _client.table("whatsapp_lids").upsert({
            "phone": phone,
            "lid": lid,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }, on_conflict="phone").execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to upsert WhatsApp LID", phone=phone, error=str(e))
        return False


async def delete_whatsapp_lid(phone: str, lid: str | None = None) -> bool:
    """Remove a stale persisted phone -> @lid mapping (optionally guarded by exact lid)."""
    if not phone or _client is None:
        return False
    try:
        query = _client.table("whatsapp_lids").delete().eq("phone", phone)
        if lid:
            query = query.eq("lid", lid)
        query.execute()
        return True
    except Exception as e:
        log_error(logger, "Failed to delete WhatsApp LID", phone=phone, error=str(e))
        return False
