"""
Main conversation router.
Handles language selection, intent detection, special commands,
returning user recognition, and routes to the correct flow handler.

v1.3 changes:
  - Added Punjabi (option 4) and Marathi (option 5) language support
  - Language map updated to 5 options
  - All inline language dicts include punjabi/marathi variants
"""

import json
from datetime import datetime, timezone, timedelta

from bot.messages import (
    get_message, WELCOME_LANGUAGE_SELECT, INVALID_LANGUAGE_CHOICE,
    INTENT_SELECTION, INVALID_INTENT_CHOICE,
    PAUSE_CONFIRMED, RESUME_CONFIRMED,
    STOP_CONFIRMED, NOT_REGISTERED,
    GENERIC_ERROR, HELP_MESSAGE,
    RETURNING_WORKER_GREETING, RETURNING_EMPLOYER_GREETING,
    RETURNING_EMPLOYER_NO_HISTORY, RETURNING_RESULTS_EXPIRED,
    WORKER_ALREADY_REGISTERED,
    EMPLOYER_SEARCH_AGAIN_PROMPT,
    WORKER_MEDIA_ASK, WORKER_ADD_SKILL_ASK,
)
from bot.worker_flow import (
    handle_worker_intro, handle_worker_disambiguation,
    handle_worker_details, handle_worker_confirm,
    handle_worker_media, handle_worker_verify_id,
    handle_worker_add_skill,
    handle_worker_report_pick, handle_worker_report_reason,
    start_worker_verification, start_worker_update, start_worker_report,
    discard_staged_async,
    WORKER_INTRO_ASK,
)
from bot.employer_flow import (
    handle_employer_query, handle_employer_location,
    handle_employer_awaiting_payment, handle_employer_payment_complete,
    handle_employer_no_workers_followup, handle_employer_search_again,
    handle_employer_followup_reply,
    handle_employer_rate_pick, handle_employer_rate_score,
    EMPLOYER_ASK_QUERY,
)
from integrations.supabase_client import (
    get_conversation_if_fresh, upsert_conversation, update_conversation_state,
    get_worker_by_phone, get_workers_by_phones, set_worker_active, soft_delete_worker,
    get_recent_employer_searches, get_search, clear_worker_ping, get_user_language,
)
from integrations.whatsapp import send_message
from matching.engine import format_results_message
from intelligence.skills_taxonomy import get_canonical_display_name
from utils.text import clean_text
from utils.logger import get_logger, log_info, log_error
from utils.analytics import track
import utils.analytics as analytics

logger = get_logger("bot.router")

# Five languages now supported
LANGUAGE_MAP = {
    "1": "hindi",
    "2": "english",
    "3": "hinglish",
    "4": "punjabi",
    "5": "marathi",
}

PAUSE_COMMANDS = {"pause", "रोको", "rok", "rokdo", "roko", "rok do"}
VERIFY_COMMANDS = {"verify", "verified", "badge", "id"}
PHOTO_COMMANDS = {"photo", "foto", "pic", "voice", "voice note", "awaaz"}
REPORT_COMMANDS = {"report", "रिपोर्ट", "shikayat", "shikait", "शिकायत", "complaint", "takrar"}
LANGUAGE_COMMANDS = {"language", "lang", "bhasha", "भाषा", "bhasa", "boli", "ਭਾਸ਼ਾ"}
RESUME_COMMANDS = {"resume", "चालू करो", "chalu", "chalu karo", "active"}
UPDATE_COMMANDS = {"update", "बदलो", "badlo", "change"}
STOP_COMMANDS = {"stop", "बंद करो", "band", "band karo", "delete"}
RESET_COMMANDS = {"reset", "start", "restart", "shuru", "naya", "hi", "hello", "helo"}
HELP_COMMANDS = {"help", "madad", "sahayata", "?", "मदद", "सहायता"}


def _parse_temp_data(convo: dict) -> dict:
    """Safely parse temp_data from conversation record."""
    raw = convo.get("temp_data")
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return {}
    elif isinstance(raw, dict):
        return raw
    return {}


def _format_search_history(searches: list[dict], lang: str) -> str:
    """Format search history for returning employer greeting."""
    lines = []
    for i, s in enumerate(searches, 1):
        skill = get_canonical_display_name(s.get("canonical_skill", ""))
        area = s.get("area") or s.get("city") or ""
        pref_lang = s.get("preferred_language")
        date_str = ""
        if s.get("created_at"):
            try:
                dt = datetime.fromisoformat(s["created_at"].replace("Z", "+00:00"))
                date_str = dt.strftime("%d %b %Y")
            except Exception:
                date_str = s["created_at"][:10]

        desc = f"• {skill}"
        if area:
            desc += f", {area}"
        if pref_lang:
            desc += f" ({pref_lang})"
        if date_str:
            desc += f" — {date_str}"
        lines.append(desc)
    return "\n".join(lines)


def _is_search_replayable(search: dict) -> bool:
    """Check if a search's results can be replayed (within 7 days)."""
    created = search.get("created_at")
    if not created:
        return False
    try:
        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - dt) < timedelta(days=7)
    except Exception:
        return False


async def _handle_returning_worker(phone: str, worker: dict, convo: dict | None,
                                    temp_data: dict) -> None:
    """Handle a returning registered worker."""
    lang = temp_data.get("language", "hinglish")

    name = worker.get("name", "Worker")
    skills_list = worker.get("skills") or [worker.get("canonical_skill", "")]
    skills_display = ", ".join(get_canonical_display_name(s) for s in skills_list if s)
    area = worker.get("area", "")
    city = worker.get("city", "")
    experience = worker.get("experience_years", 0) or 0
    is_active = worker.get("is_active", True)

    if is_active:
        status_map = {
            "hindi": "चालू ✅", "english": "Active ✅",
            "hinglish": "Chalu ✅", "punjabi": "Chalu ✅", "marathi": "सुरू ✅",
        }
        status = status_map.get(lang, "Chalu ✅")
        toggle = get_message({
            "hindi": "लिस्टिंग रोकें (Pause)",
            "english": "Pause listing",
            "hinglish": "Listing rok do (Pause)",
            "punjabi": "Listing rok do (Pause)",
            "marathi": "Listing थांबवा (Pause)",
        }, lang)
    else:
        status_map = {
            "hindi": "रुका हुआ", "english": "Paused",
            "hinglish": "Ruka hua", "punjabi": "Ruki hoi", "marathi": "थांबवलेली",
        }
        status = status_map.get(lang, "Ruka hua")
        toggle = get_message({
            "hindi": "लिस्टिंग चालू करें (Resume)",
            "english": "Resume listing",
            "hinglish": "Listing chalu karo (Resume)",
            "punjabi": "Listing chalu karo (Resume)",
            "marathi": "Listing सुरू करा (Resume)",
        }, lang)

    msg = get_message(RETURNING_WORKER_GREETING, lang,
                      name=name, skills=skills_display,
                      area=area, city=city, experience=experience,
                      status=status, toggle_action=toggle)

    track(phone, analytics.RETURNING_USER, {"user_type": "worker"})
    await upsert_conversation(phone, "RETURNING_WORKER_MENU", temp_data, user_type="worker")
    await send_message(phone, msg)


async def _handle_returning_employer(phone: str, convo: dict | None,
                                      temp_data: dict) -> None:
    """Handle a returning employer with search history."""
    lang = temp_data.get("language", "hinglish")

    searches = await get_recent_employer_searches(phone, limit=3)

    if not searches:
        msg = get_message(RETURNING_EMPLOYER_NO_HISTORY, lang)
        track(phone, analytics.RETURNING_USER, {"user_type": "employer", "has_history": False})
        await upsert_conversation(phone, "RETURNING_EMPLOYER_MENU", temp_data, user_type="employer")
        await send_message(phone, msg)
        return

    history_str = _format_search_history(searches, lang)
    msg = get_message(RETURNING_EMPLOYER_GREETING, lang, search_history=history_str)

    temp_data["_last_search_id"] = searches[0].get("id")
    temp_data["_last_search_replayable"] = _is_search_replayable(searches[0])
    temp_data.pop("_last_search_results_data", None)

    track(phone, analytics.RETURNING_USER, {"user_type": "employer", "has_history": True})
    await upsert_conversation(phone, "RETURNING_EMPLOYER_MENU", temp_data, user_type="employer")
    await send_message(phone, msg)


async def route_message(phone: str, text: str, msg_type: str = "text",
                         media_bytes: bytes | None = None,
                         search_price_paise: int = 2000,
                         max_results: int = 5,
                         app_base_url: str = "",
                         similarity_threshold: float = 0.65,
                         payment_enabled: bool = True,
                         geo_max_radius_km: float = 15.0) -> None:
    """
    Main routing function — called for every incoming message.
    """
    cleaned = clean_text(text)
    lower = cleaned.lower()

    convo = await get_conversation_if_fresh(phone, ttl_hours=6)

    if convo:
        state = convo.get("state", "IDLE")
        user_type = convo.get("user_type")
        temp_data = _parse_temp_data(convo)
    else:
        state = "IDLE"
        user_type = None
        temp_data = {}

    lang = temp_data.get("language", "hinglish")

    # ══════════════════════════════════════════════════════════
    # GLOBAL HELP
    # ══════════════════════════════════════════════════════════
    if lower in HELP_COMMANDS:
        await send_message(phone, get_message(HELP_MESSAGE, lang))
        return

    # ══════════════════════════════════════════════════════════
    # GLOBAL LANGUAGE SWITCH — works from any state, any user type.
    # Keeps the rest of temp_data; after picking, returning users land
    # back on their menu in the new language.
    # ══════════════════════════════════════════════════════════
    if lower in LANGUAGE_COMMANDS:
        temp_data["_lang_switch"] = True
        await upsert_conversation(phone, "LANGUAGE_SELECTED", temp_data)
        await send_message(phone, WELCOME_LANGUAGE_SELECT)
        return

    # ══════════════════════════════════════════════════════════
    # GLOBAL RESET
    # ══════════════════════════════════════════════════════════
    if lower in RESET_COMMANDS and state not in ("IDLE", "LANGUAGE_SELECTED"):
        track(phone, analytics.RESET_TRIGGERED, {"from_state": state})
        await discard_staged_async(temp_data)

        worker = await get_worker_by_phone(phone)
        if worker and worker.get("name") != "[DELETED]":
            await _handle_returning_worker(phone, worker, convo, temp_data)
            return

        searches = await get_recent_employer_searches(phone, limit=1)
        if searches:
            await _handle_returning_employer(phone, convo, temp_data)
            return

        await upsert_conversation(phone, "LANGUAGE_SELECTED", {}, user_type=None)
        await send_message(phone, WELCOME_LANGUAGE_SELECT)
        return

    # ── Special commands (registered workers, even after employer switch or TTL expiry) ──
    _worker_command_match = (
        lower in PAUSE_COMMANDS
        or lower in RESUME_COMMANDS
        or lower in UPDATE_COMMANDS
        or lower in PHOTO_COMMANDS
        or lower in REPORT_COMMANDS
        or lower in STOP_COMMANDS
        or lower in VERIFY_COMMANDS
    )
    _existing_worker: dict | None = None
    is_worker_role = user_type == "worker" or bool(temp_data.get("_is_worker"))
    _allow_worker_cmds = (
        is_worker_role and state not in ("IDLE", "LANGUAGE_SELECTED", "INTENT_SELECTED")
    )
    if _worker_command_match and state == "IDLE" and user_type is None:
        # Conversation may have expired (>6h TTL) before worker replied ACTIVE/PAUSE/etc.
        _existing_worker = await get_worker_by_phone(phone)
        if _existing_worker and _existing_worker.get("name") != "[DELETED]":
            _allow_worker_cmds = True
            if "language" not in temp_data:
                lang = await get_user_language(phone)
                temp_data["language"] = lang
    if _allow_worker_cmds:
        if lower in PAUSE_COMMANDS:
            worker = _existing_worker if _existing_worker is not None else await get_worker_by_phone(phone)
            if worker and worker.get("name") != "[DELETED]":
                if not await set_worker_active(phone, False):
                    await send_message(phone, get_message(GENERIC_ERROR, lang))
                    return
                await clear_worker_ping(phone)
                await send_message(phone, get_message(PAUSE_CONFIRMED, lang))
                track(phone, analytics.WORKER_PROFILE_PAUSED)
            else:
                await send_message(phone, get_message(NOT_REGISTERED, lang))
            return

        if lower in RESUME_COMMANDS:
            worker = _existing_worker if _existing_worker is not None else await get_worker_by_phone(phone)
            if worker and worker.get("name") != "[DELETED]":
                if not await set_worker_active(phone, True):
                    await send_message(phone, get_message(GENERIC_ERROR, lang))
                    return
                await clear_worker_ping(phone)
                await send_message(phone, get_message(RESUME_CONFIRMED, lang))
                track(phone, analytics.WORKER_PROFILE_RESUMED)
            else:
                await send_message(phone, get_message(NOT_REGISTERED, lang))
            return

        if lower in UPDATE_COMMANDS:
            await start_worker_update(phone, temp_data)
            track(phone, analytics.WORKER_PROFILE_UPDATED)
            return

        if lower in PHOTO_COMMANDS:
            worker = _existing_worker if _existing_worker is not None else await get_worker_by_phone(phone)
            if worker and worker.get("name") != "[DELETED]":
                temp_data.setdefault("language", lang)
                await upsert_conversation(phone, "WORKER_MEDIA", temp_data, user_type="worker")
                await send_message(phone, get_message(WORKER_MEDIA_ASK, lang))
            else:
                await send_message(phone, get_message(NOT_REGISTERED, lang))
            return

        if lower in REPORT_COMMANDS:
            await start_worker_report(phone, temp_data)
            return

        if lower in STOP_COMMANDS:
            worker = _existing_worker if _existing_worker is not None else await get_worker_by_phone(phone)
            if worker and worker.get("name") != "[DELETED]":
                if not await soft_delete_worker(phone):
                    await send_message(phone, get_message(GENERIC_ERROR, lang))
                    return
            await discard_staged_async(temp_data)
            await upsert_conversation(phone, "IDLE", {}, user_type=None)
            await send_message(phone, get_message(STOP_CONFIRMED, lang))
            track(phone, analytics.WORKER_PROFILE_DELETED)
            return

        if lower in VERIFY_COMMANDS:
            await start_worker_verification(phone, temp_data)
            return

    # ── New/returning user detection ──
    if state == "IDLE" and user_type is None:
        worker = await get_worker_by_phone(phone)
        if worker and worker.get("name") != "[DELETED]":
            await _handle_returning_worker(phone, worker, convo, temp_data)
            return

        searches = await get_recent_employer_searches(phone, limit=1)
        if searches:
            await _handle_returning_employer(phone, convo, temp_data)
            return

        track(phone, analytics.FIRST_MESSAGE)
        await upsert_conversation(phone, "LANGUAGE_SELECTED", temp_data, user_type=None)
        await send_message(phone, WELCOME_LANGUAGE_SELECT)
        return

    # ── Returning Worker Menu ──
    if state == "RETURNING_WORKER_MENU":
        if lower == "1":
            await clear_worker_ping(phone)
            await start_worker_update(phone, temp_data)
            return
        elif lower == "2":
            worker = await get_worker_by_phone(phone)
            if worker and worker.get("name") != "[DELETED]":
                new_active = not worker.get("is_active", True)
                if not await set_worker_active(phone, new_active):
                    await send_message(phone, get_message(GENERIC_ERROR, lang))
                    return
                await clear_worker_ping(phone)
                if new_active:
                    await send_message(phone, get_message(RESUME_CONFIRMED, lang))
                else:
                    await send_message(phone, get_message(PAUSE_CONFIRMED, lang))
            await upsert_conversation(phone, "WORKER_COMPLETE", temp_data, user_type="worker")
            return
        elif lower == "3":
            await clear_worker_ping(phone)
            temp_data["intent"] = "employer"
            temp_data["_is_worker"] = True
            await upsert_conversation(phone, "EMPLOYER_QUERY", temp_data, user_type="employer")
            await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
            return
        elif lower == "4":
            worker = await get_worker_by_phone(phone)
            if worker and worker.get("name") != "[DELETED]":
                if not await soft_delete_worker(phone):
                    await send_message(phone, get_message(GENERIC_ERROR, lang))
                    return
            await discard_staged_async(temp_data)
            await upsert_conversation(phone, "IDLE", {}, user_type=None)
            await send_message(phone, get_message(STOP_CONFIRMED, lang))
            track(phone, analytics.WORKER_PROFILE_DELETED)
            return
        elif lower == "5":
            await clear_worker_ping(phone)
            await update_conversation_state(phone, "WORKER_ADD_SKILL", temp_data)
            await send_message(phone, get_message(WORKER_ADD_SKILL_ASK, lang))
            return
        else:
            worker = await get_worker_by_phone(phone)
            if worker:
                await _handle_returning_worker(phone, worker, convo, temp_data)
            return

    # ── Returning Employer Menu ──
    if state == "RETURNING_EMPLOYER_MENU":
        if lower == "1":
            if not temp_data.get("_last_search_replayable"):
                await send_message(phone, get_message(RETURNING_RESULTS_EXPIRED, lang))
                temp_data["intent"] = "employer"
                await upsert_conversation(phone, "EMPLOYER_QUERY", temp_data,
                                           user_type="employer")
                await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
                return

            last_search_id = temp_data.get("_last_search_id")
            results_json = None
            if last_search_id:
                search_row = await get_search(last_search_id)
                results_json = (search_row or {}).get("results_data")
            if results_json:
                try:
                    results = json.loads(results_json) if isinstance(results_json, str) else results_json
                    # Re-check live status in one batch query so paused/deleted workers are never replayed (B17).
                    candidate_phones = [w.get("phone") for w in (results or []) if w.get("phone")]
                    live_map = await get_workers_by_phones(candidate_phones)
                    live_results = []
                    for w in (results or []):
                        wp = w.get("phone")
                        cur = live_map.get(wp) if wp else None
                        if (
                            cur
                            and cur.get("name") != "[DELETED]"
                            and cur.get("is_active", False)
                            and cur.get("approval_status") == "approved"
                        ):
                            live_results.append(w)
                    if live_results:
                        msg = format_results_message(live_results, lang)
                        await send_message(phone, msg)
                        track(phone, analytics.EMPLOYER_RESULTS_REPLAYED)
                    else:
                        await send_message(phone, get_message(RETURNING_RESULTS_EXPIRED, lang))
                except Exception as e:
                    log_error(logger, "Failed to replay results", error=str(e))
                    await send_message(phone, get_message(GENERIC_ERROR, lang))
            else:
                await send_message(phone, get_message(RETURNING_RESULTS_EXPIRED, lang))

            temp_data["intent"] = "employer"
            await upsert_conversation(phone, "EMPLOYER_QUERY", temp_data,
                                       user_type="employer")
            await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
            return

        elif lower == "2":
            temp_data["intent"] = "employer"
            await upsert_conversation(phone, "EMPLOYER_QUERY", temp_data,
                                       user_type="employer")
            await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
            return
        elif lower == "3":
            new_td = {"language": lang, "intent": "worker"}
            worker = await get_worker_by_phone(phone)
            if worker and worker.get("name") != "[DELETED]":
                skill_display = get_canonical_display_name(
                    worker.get("canonical_skill", ""))
                await send_message(phone, get_message(
                    WORKER_ALREADY_REGISTERED, lang,
                    name=worker.get("name", ""),
                    skill=skill_display,
                ))
                new_td["_existing_worker"] = True
                new_td["_is_worker"] = True
                await upsert_conversation(phone, "WORKER_ALREADY_EXISTS", new_td,
                                           user_type="worker")
                return
            await upsert_conversation(phone, "WORKER_INTRO", new_td, user_type="worker")
            await send_message(phone, get_message(WORKER_INTRO_ASK, lang))
            return
        else:
            await _handle_returning_employer(phone, convo, temp_data)
            return

    # ── Language Selection — accepts 1–5 now ──
    if state == "LANGUAGE_SELECTED":
        if lower in LANGUAGE_MAP:
            lang = LANGUAGE_MAP[lower]
            temp_data["language"] = lang
            track(phone, analytics.LANGUAGE_SELECTED, {"language": lang})

            # Mid-session switch: bounce returning users straight back to
            # their menu in the new language instead of intent selection.
            if temp_data.pop("_lang_switch", False):
                worker = await get_worker_by_phone(phone)
                if worker and worker.get("name") != "[DELETED]":
                    await _handle_returning_worker(phone, worker, convo, temp_data)
                    return
                searches = await get_recent_employer_searches(phone, limit=1)
                if searches:
                    await _handle_returning_employer(phone, convo, temp_data)
                    return

            await update_conversation_state(phone, "INTENT_SELECTED", temp_data)
            await send_message(phone, get_message(INTENT_SELECTION, lang))
        else:
            await send_message(phone, get_message(INVALID_LANGUAGE_CHOICE, "hinglish"))
        return

    # ── Intent Selection ──
    if state == "INTENT_SELECTED":
        if lower == "1":
            temp_data["intent"] = "worker"
            track(phone, analytics.INTENT_SELECTED, {"intent": "worker"})

            worker = await get_worker_by_phone(phone)
            if worker and worker.get("name") != "[DELETED]":
                skill_display = get_canonical_display_name(
                    worker.get("canonical_skill", ""))
                await send_message(phone, get_message(
                    WORKER_ALREADY_REGISTERED, lang,
                    name=worker.get("name", ""),
                    skill=skill_display,
                ))
                temp_data["_existing_worker"] = True
                await upsert_conversation(phone, "WORKER_ALREADY_EXISTS", temp_data,
                                           user_type="worker")
                return

            track(phone, analytics.WORKER_REG_STARTED)
            await upsert_conversation(phone, "WORKER_INTRO", temp_data, user_type="worker")
            await send_message(phone, get_message(WORKER_INTRO_ASK, lang))
        elif lower == "2":
            temp_data["intent"] = "employer"
            track(phone, analytics.INTENT_SELECTED, {"intent": "employer"})
            await upsert_conversation(phone, "EMPLOYER_QUERY", temp_data,
                                       user_type="employer")
            await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
        else:
            await send_message(phone, get_message(INVALID_INTENT_CHOICE, lang))
        return

    # ── Worker Already Exists ──
    if state == "WORKER_ALREADY_EXISTS":
        if lower == "1":
            await start_worker_update(phone, temp_data)
        else:
            track(phone, analytics.RETURNING_WORKER_KEPT_PROFILE)
            worker = await get_worker_by_phone(phone)
            if worker and worker.get("name") != "[DELETED]":
                await _handle_returning_worker(phone, worker, convo, temp_data)
            else:
                await upsert_conversation(phone, "LANGUAGE_SELECTED", {}, user_type=None)
                await send_message(phone, WELCOME_LANGUAGE_SELECT)
        return

    # ══════════════════════════════════════════════════════════
    # WORKER FLOW
    # ══════════════════════════════════════════════════════════

    if state == "WORKER_INTRO":
        if temp_data.get("_awaiting_disambiguation"):
            await handle_worker_disambiguation(phone, cleaned, temp_data)
        else:
            await handle_worker_intro(phone, cleaned, temp_data)
        return

    if state == "WORKER_DETAILS":
        await handle_worker_details(phone, cleaned, temp_data)
        return

    if state == "WORKER_CONFIRM":
        await handle_worker_confirm(phone, cleaned, temp_data)
        return

    if state == "WORKER_MEDIA":
        await handle_worker_media(phone, cleaned, temp_data,
                                   msg_type=msg_type, media_bytes=media_bytes)
        return

    if state == "WORKER_VERIFY_ID":
        await handle_worker_verify_id(phone, cleaned, temp_data,
                                       msg_type=msg_type, media_bytes=media_bytes)
        return

    if state == "WORKER_ADD_SKILL":
        await handle_worker_add_skill(phone, cleaned, temp_data)
        return

    if state == "WORKER_REPORT_PICK":
        await handle_worker_report_pick(phone, cleaned, temp_data)
        return

    if state == "WORKER_REPORT_REASON":
        await handle_worker_report_reason(phone, cleaned, temp_data)
        return

    if state == "WORKER_COMPLETE":
        worker = await get_worker_by_phone(phone)
        if worker and worker.get("name") != "[DELETED]":
            await _handle_returning_worker(phone, worker, convo, temp_data)
        else:
            await upsert_conversation(phone, "LANGUAGE_SELECTED", {}, user_type=None)
            await send_message(phone, WELCOME_LANGUAGE_SELECT)
        return

    # ══════════════════════════════════════════════════════════
    # EMPLOYER FLOW
    # ══════════════════════════════════════════════════════════

    if state == "EMPLOYER_QUERY":
        await handle_employer_query(
            phone, cleaned, temp_data,
            search_price_paise=search_price_paise,
            max_results=max_results,
            app_base_url=app_base_url,
            payment_enabled=payment_enabled,
            geo_max_radius_km=geo_max_radius_km,
            similarity_threshold=similarity_threshold,
        )
        return

    if state == "EMPLOYER_LOCATION":
        await handle_employer_location(phone, cleaned, temp_data)
        return

    if state == "EMPLOYER_AWAITING_PAYMENT":
        await handle_employer_awaiting_payment(phone, cleaned, temp_data)
        return

    if state == "EMPLOYER_NO_WORKERS_FOLLOWUP":
        await handle_employer_no_workers_followup(
            phone, cleaned, temp_data,
            search_price_paise=search_price_paise,
            max_results=max_results,
            app_base_url=app_base_url,
            payment_enabled=payment_enabled,
            geo_max_radius_km=geo_max_radius_km,
            similarity_threshold=similarity_threshold,
        )
        return

    if state == "EMPLOYER_FOLLOWUP_REPLY":
        await handle_employer_followup_reply(
            phone, cleaned, temp_data,
            search_price_paise=search_price_paise,
            max_results=max_results,
            app_base_url=app_base_url,
            payment_enabled=payment_enabled,
            geo_max_radius_km=geo_max_radius_km,
            similarity_threshold=similarity_threshold,
        )
        return

    if state == "EMPLOYER_RATE_PICK":
        await handle_employer_rate_pick(phone, cleaned, temp_data)
        return

    if state == "EMPLOYER_RATE_SCORE":
        await handle_employer_rate_score(phone, cleaned, temp_data)
        return

    if state == "EMPLOYER_SEARCH_AGAIN":
        await handle_employer_search_again(
            phone, cleaned, temp_data,
            search_price_paise=search_price_paise,
            max_results=max_results,
            app_base_url=app_base_url,
            payment_enabled=payment_enabled,
            geo_max_radius_km=geo_max_radius_km,
            similarity_threshold=similarity_threshold,
        )
        return

    if state == "EMPLOYER_COMPLETE":
        await upsert_conversation(phone, "EMPLOYER_SEARCH_AGAIN", temp_data,
                                   user_type="employer")
        await send_message(phone, get_message(EMPLOYER_SEARCH_AGAIN_PROMPT, lang))
        return

    # ── Fallback: unknown state ──
    log_error(logger, "Unknown conversation state", phone=phone, state=state)
    await upsert_conversation(phone, "LANGUAGE_SELECTED", {}, user_type=None)
    await send_message(phone, WELCOME_LANGUAGE_SELECT)