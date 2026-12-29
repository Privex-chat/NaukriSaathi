"""
Simplified employer search state machine.
Reduces from 6+ messages to 3 by extracting skill+area+city from one message.

Flow:
  1. EMPLOYER_QUERY    → Employer describes what they need (extract everything)
  2. EMPLOYER_CONFIRM  → Show count + payment link (or free results)
  3. EMPLOYER_COMPLETE → Results sent after payment

v1.3: Added Punjabi and Marathi language support to all message templates.
"""

import asyncio
import json
from bot.messages import (
    get_message, GENERIC_ERROR,
    EMPLOYER_NO_WORKERS_NOTIFY_ASK, EMPLOYER_NOTIFY_REGISTERED,
    EMPLOYER_PAYMENT_PENDING,
    EMPLOYER_SEARCH_AGAIN_PROMPT,
    EMPLOYER_FOLLOWUP_POSITIVE_REPLY, EMPLOYER_FOLLOWUP_RETRY_REPLY,
    EMPLOYER_BLOCKED,
    RATE_PICK_WORKER, RATE_ASK_SCORE, RATE_THANKS,
)
from intelligence.entity_extractor import extract_employer_query
from intelligence.skills_taxonomy import resolve_skill, get_canonical_display_name
from integrations.supabase_client import (
    update_conversation_state, upsert_conversation,
    create_search, update_search, create_payment, get_search,
    create_worker_leads, mark_search_followup, create_rating,
    get_employer_report_count,
)
from integrations.whatsapp import send_message, send_image, send_audio, send_typing_bg
from integrations.razorpay_client import create_payment_link
from matching.engine import find_workers, format_results_message, serialize_results
from utils.text import clean_text, extract_number, is_affirmative, is_negative
from utils.request_guard import LLMBudgetExceededError
from utils.logger import get_logger, log_info, log_error, log_warning
from utils.analytics import track
import utils.analytics as analytics

logger = get_logger("bot.employer_flow_v2")


def _get_lang(temp_data: dict) -> str:
    return temp_data.get("language", "hinglish")


def _build_lead_rows(workers: list[dict], *, search_id: str,
                      employer_phone: str, skill: str,
                      area: str, city: str) -> list[dict]:
    """Build worker_leads insert payloads from a delivered worker list."""
    rows = []
    for w in workers:
        worker_id = w.get("id")
        worker_phone = w.get("phone")
        if not worker_id or not worker_phone:
            continue
        rows.append({
            "worker_id": worker_id,
            "worker_phone": worker_phone,
            "search_id": search_id or None,
            "employer_phone": employer_phone,
            "skill": skill,
            "area": area,
            "city": city,
            "status": "delivered",
        })
    return rows


async def _send_worker_media(phone: str, workers: list[dict],
                              limit: int = 3) -> None:
    """
    After the text results, forward photos / voice intros for the top
    workers who have them. Voice intros are the "resume" for low-literacy
    users — this is where trust is built. Capped to avoid flooding.
    """
    sent = 0
    for w in workers:
        if sent >= limit:
            break
        photo = w.get("photo_url")
        voice = w.get("voice_intro_url")
        if not photo and not voice:
            continue
        name = w.get("name", "Worker")
        try:
            if photo:
                await send_image(phone, photo, caption=name)
            if voice:
                await send_audio(phone, voice)
            sent += 1
            await asyncio.sleep(0.5)
        except Exception as e:
            log_error(logger, "Failed to forward worker media",
                      worker=name, error=str(e))


# ─── Message templates ──────────────────────────────────────

EMPLOYER_ASK_QUERY = {
    "hindi": (
        "आपको कैसा वर्कर चाहिए? बस बताएं:\n\n"
        "जैसे: \"Sector 17 Chandigarh में plumber चाहिए\"\n"
        "या: \"Mohali Phase 5 में सफाई के लिए maid\""
    ),
    "english": (
        "What kind of worker do you need? Just tell me:\n\n"
        "Example: \"plumber in Sector 17 Chandigarh\"\n"
        "Or: \"maid for cleaning, Mohali Phase 5\""
    ),
    "hinglish": (
        "Aapko kaisa worker chahiye? Bas bata do:\n\n"
        "Jaise: \"plumber chahiye Sector 17 Chandigarh mein\"\n"
        "Ya: \"maid for cleaning, Mohali Phase 5\""
    ),
    "punjabi": (
        "Tenu kaisa worker chahida hai? Bas dasso:\n\n"
        "Jaise: \"plumber chahida hai Sector 17 Chandigarh vich\"\n"
        "Ya: \"maid for cleaning, Mohali Phase 5\""
    ),
    "marathi": (
        "तुम्हाला कसा worker हवा आहे? फक्त सांगा:\n\n"
        "उदा: \"plumber hava ahe Sector 17 Chandigarh madhe\"\n"
        "किंवा: \"maid for cleaning, Pune Kothrud\""
    ),
}

EMPLOYER_ASK_AREA_CITY = {
    "hindi": "किस area और city में {skill} चाहिए?",
    "english": "Which area and city do you need {skill} in?",
    "hinglish": "Kis area aur city mein {skill} chahiye?",
    "punjabi": "Kis area te city vich {skill} chahida hai?",
    "marathi": "कोणत्या area आणि city मध्ये {skill} हवा आहे?",
}

EMPLOYER_CONFIRM_AND_PAY = {
    "hindi": (
        "{area} में {count} {skill} उपलब्ध हैं!\n\n"
        "उनकी जानकारी पाने के लिए सिर्फ ₹{price} भुगतान करें:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — सब चलेगा)\n\n"
        "रद्द करना हो तो NAHI भेजें"
    ),
    "english": (
        "{count} {skill}(s) available in {area}!\n\n"
        "Pay ₹{price} to get their contact details:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — all accepted)\n\n"
        "Send NAHI to cancel"
    ),
    "hinglish": (
        "{area} mein {count} {skill} available hain!\n\n"
        "Unki details paane ke liye sirf ₹{price} pay karo:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — sab chalega)\n\n"
        "NAHI bhejo agar cancel karna hai"
    ),
    "punjabi": (
        "{area} vich {count} {skill} available hain!\n\n"
        "Unna di details laen lyi sirf ₹{price} pay karo:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — sab chalega)\n\n"
        "NAHI bhejo je cancel karna hai"
    ),
    "marathi": (
        "{area} मध्ये {count} {skill} उपलब्ध आहेत!\n\n"
        "त्यांचे details मिळवण्यासाठी फक्त ₹{price} pay करा:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — सर्व स्वीकारले जातात)\n\n"
        "NAHI पाठवा जर रद्द करायचे असेल"
    ),
}

EMPLOYER_FREE_RESULTS = {
    "hindi": "ये रहे आपके इलाके के वर्कर:",
    "english": "Here are workers in your area:",
    "hinglish": "Yeh rahi aapke area ke workers ki list:",
    "punjabi": "Eh rahi tere area de workers di list:",
    "marathi": "हे तुमच्या भागातील workers आहेत:",
}

EMPLOYER_PAYMENT_DONE = {
    "hindi": "✅ पेमेंट मिल गया! ये रहे आपके इलाके के वर्कर:",
    "english": "✅ Payment received! Here are workers in your area:",
    "hinglish": "✅ Payment mila! Yahan hain aapke area ke workers:",
    "punjabi": "✅ Payment mil gaya! Eh hain tere area de workers:",
    "marathi": "✅ Payment मिळाले! हे तुमच्या भागातील workers आहेत:",
}


# ─── State Handlers ─────────────────────────────────────────

async def handle_employer_query(phone: str, text: str, temp_data: dict,
                                 search_price_paise: int = 2000,
                                 max_results: int = 5,
                                 app_base_url: str = "",
                                 payment_enabled: bool = True,
                                 geo_max_radius_km: float = 15.0,
                                 similarity_threshold: float = 0.65) -> None:
    """
    EMPLOYER_QUERY: Extract skill, area, city from one message.
    If we have enough, jump straight to confirm+pay.
    """
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if not cleaned:
        await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
        return

    # ── Blocked-employer gate ──────────────────────────────────────
    # 3+ distinct workers reporting this number in 90 days = no service.
    # Checked before any LLM spend.
    if await get_employer_report_count(phone) >= 3:
        track(phone, analytics.EMPLOYER_BLOCKED_ATTEMPT)
        await update_conversation_state(phone, "EMPLOYER_COMPLETE", temp_data)
        await send_message(phone, get_message(EMPLOYER_BLOCKED, lang))
        return

    # ── Non-blocking typing indicator while the pipeline runs ──────
    send_typing_bg(phone, 30000)

    track(phone, analytics.EMPLOYER_SEARCH_STARTED, {"raw_query": cleaned[:100]})

    try:
        extracted = await extract_employer_query(cleaned)
    except LLMBudgetExceededError:
        raise
    except Exception as e:
        log_error(logger, "Employer extraction failed", error=str(e))
        extracted = {"canonical_skill": None, "area": None, "city": None, "confidence": "low"}

    canonical = extracted.get("canonical_skill")
    if canonical:
        resolved = resolve_skill(canonical)
        if resolved:
            canonical = resolved
    if not canonical:
        canonical = resolve_skill(cleaned)

    if not canonical:
        # Taxonomy gap signal — these terms drive taxonomy growth.
        track(phone, analytics.SEARCH_TERM_UNRESOLVED, {"term": cleaned[:80]})
        await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
        return

    temp_data["canonical_skill"] = canonical
    temp_data["skill_raw"] = extracted.get("skill_raw", cleaned)
    # Reset previous search location & preferences so stale values never leak into a new query.
    for key in ("area", "city", "preferred_gender", "verified_only", "job_type",
                "preferred_language"):
        temp_data.pop(key, None)
    if extracted.get("area"):
        temp_data["area"] = extracted["area"]
    if extracted.get("city"):
        temp_data["city"] = extracted["city"]
    if extracted.get("preferred_gender") in ("male", "female"):
        temp_data["preferred_gender"] = extracted["preferred_gender"]
    if extracted.get("verified_only") is True:
        temp_data["verified_only"] = True
    if extracted.get("job_type") in ("one_time", "part_time", "full_time"):
        temp_data["job_type"] = extracted["job_type"]
    if extracted.get("preferred_language"):
        temp_data["preferred_language"] = extracted["preferred_language"]

    temp_data["_search_price_paise"] = search_price_paise
    temp_data["_max_results"] = max_results
    temp_data["_app_base_url"] = app_base_url
    temp_data["_payment_enabled"] = payment_enabled
    temp_data["_geo_max_radius_km"] = geo_max_radius_km
    temp_data["_similarity_threshold"] = similarity_threshold

    if temp_data.get("city") or temp_data.get("area"):
        await _check_and_offer_results(phone, temp_data)
    else:
        skill_display = get_canonical_display_name(canonical)
        await update_conversation_state(phone, "EMPLOYER_LOCATION", temp_data)
        await send_message(phone, get_message(EMPLOYER_ASK_AREA_CITY, lang,
                                               skill=skill_display))


async def handle_employer_location(phone: str, text: str, temp_data: dict) -> None:
    """EMPLOYER_LOCATION: Collect area/city when not provided initially."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if not cleaned:
        skill_display = get_canonical_display_name(temp_data.get("canonical_skill", ""))
        await send_message(phone, get_message(EMPLOYER_ASK_AREA_CITY, lang,
                                               skill=skill_display))
        return

    # ── Typing indicator (same pattern as handle_employer_query) ──
    send_typing_bg(phone, 30000)

    try:
        extracted = await extract_employer_query(cleaned)
    except LLMBudgetExceededError:
        raise
    except Exception:
        extracted = {}

    extracted_area = extracted.get("area")
    extracted_city = extracted.get("city")

    # Preferences can arrive in the location message too ("Sector 17, ladies only")
    if extracted.get("preferred_gender") in ("male", "female"):
        temp_data["preferred_gender"] = extracted["preferred_gender"]
    if extracted.get("verified_only") is True:
        temp_data["verified_only"] = True
    if extracted.get("job_type") in ("one_time", "part_time", "full_time"):
        temp_data["job_type"] = extracted["job_type"]
    if extracted.get("preferred_language"):
        temp_data["preferred_language"] = extracted["preferred_language"]

    if extracted_area:
        temp_data["area"] = extracted_area
    if extracted_city:
        temp_data["city"] = extracted_city
    elif not temp_data.get("city") and not extracted_area:
        temp_data["city"] = cleaned

    if not temp_data.get("area") and cleaned != temp_data.get("city"):
        temp_data["area"] = cleaned

    if temp_data.get("area") and temp_data.get("area") == temp_data.get("city"):
        temp_data["area"] = ""

    await _check_and_offer_results(phone, temp_data)


async def _check_and_offer_results(phone: str, temp_data: dict) -> None:
    """Check if workers exist, then offer payment or free results."""
    lang = _get_lang(temp_data)
    canonical = temp_data.get("canonical_skill", "")
    city = temp_data.get("city", "")
    area = temp_data.get("area", "")
    skill_display = get_canonical_display_name(canonical)
    max_results = temp_data.get("_max_results", 5)
    payment_enabled = temp_data.get("_payment_enabled", True)
    search_price_paise = temp_data.get("_search_price_paise", 2000)
    geo_max_radius_km = temp_data.get("_geo_max_radius_km", 15.0)
    similarity_threshold = temp_data.get("_similarity_threshold", 0.65)

    free_retry = bool(temp_data.get("_free_retry"))
    if free_retry:
        payment_enabled = False

    preferred_gender = temp_data.get("preferred_gender")
    verified_only = bool(temp_data.get("verified_only"))
    preferred_language = temp_data.get("preferred_language")

    exclude_ids = temp_data.get("_shown_worker_ids") or []
    location_display = f"{area}, {city}" if area and area != city else city or area

    workers = await find_workers(
        skill_query=canonical,
        area=area,
        city=city,
        max_results=max_results,
        similarity_threshold=similarity_threshold,
        preferred_language=preferred_language,
        preferred_gender=preferred_gender,
        verified_only=verified_only,
        geo_max_radius_km=geo_max_radius_km,
        exclude_worker_ids=exclude_ids,
    )

    if not workers:
        track(phone, analytics.EMPLOYER_NO_WORKERS_FOUND, {
            "skill": canonical, "city": city, "area": area
        })
        temp_data["notify_skill"] = canonical
        temp_data["notify_city"] = city
        temp_data["notify_area"] = area
        await update_conversation_state(phone, "EMPLOYER_NO_WORKERS_FOLLOWUP", temp_data)
        await send_message(phone, get_message(EMPLOYER_NO_WORKERS_NOTIFY_ASK, lang,
                                               skill=skill_display, area=location_display))
        return

    search_record = await create_search({
        "employer_phone": phone,
        "skill_query": temp_data.get("skill_raw", canonical),
        "canonical_skill": canonical,
        "area": area,
        "city": city,
        "preferred_language": preferred_language,
        "preferred_gender": preferred_gender,
        "verified_only": verified_only,
        "job_type": temp_data.get("job_type"),
        "amount_paise": search_price_paise,
        "paid": False,
        "waived": False,
        "results_sent": 0,
    })

    if not search_record:
        await send_message(phone, get_message(GENERIC_ERROR, lang))
        return

    search_id = search_record["id"]
    temp_data["search_id"] = search_id
    temp_data["worker_count"] = len(workers)

    track(phone, analytics.EMPLOYER_SEARCH_CONFIRMED, {
        "skill": canonical, "city": city, "worker_count": len(workers)
    })

    # ── Payment disabled → free results ──
    if not payment_enabled:
        results_msg = format_results_message(workers, lang, include_header=False)
        header = get_message(EMPLOYER_FREE_RESULTS, lang)
        sent = await send_message(phone, f"{header}\n\n{results_msg}")
        if not sent:
            log_error(logger, "Failed to deliver free search results", search_id=search_id, phone=phone)
            return
        temp_data.pop("_free_retry", None)
        await _send_worker_media(phone, workers)

        upd_payload = {
            "waived": True,
            "results_sent": len(workers),
            "results_data": json.dumps(serialize_results(workers)),
        }
        if not await update_search(search_id, upd_payload):
            if not await update_search(search_id, upd_payload):
                log_error(logger, "Failed to update free search after delivery",
                          search_id=search_id, phone=phone)
        delivered_ids = [w.get("id") for w in workers if w.get("id")]
        merged = list(exclude_ids) + [i for i in delivered_ids if i not in exclude_ids]
        temp_data["_shown_worker_ids"] = merged

        lead_rows = _build_lead_rows(
            workers, search_id=search_id, employer_phone=phone,
            skill=canonical, area=area, city=city,
        )
        if lead_rows:
            try:
                await create_worker_leads(lead_rows)
            except Exception as e:
                log_error(logger, "Failed to create worker leads (free path)", error=str(e))

        await update_conversation_state(phone, "EMPLOYER_COMPLETE", temp_data)
        track(phone, analytics.EMPLOYER_RESULTS_SENT, {"count": len(workers), "free": True})
        return

    # ── Payment enabled → Razorpay link ──
    payment = await create_payment_link(
        search_id=search_id,
        employer_phone=phone,
        amount_paise=search_price_paise,
    )

    if not payment:
        await send_message(phone, get_message(GENERIC_ERROR, lang))
        return

    pay_record = await create_payment({
        "razorpay_id": payment["id"],
        "search_id": search_id,
        "employer_phone": phone,
        "amount_paise": search_price_paise,
        "status": "pending",
    })
    if not pay_record:
        log_error(logger, "Failed to persist payment record",
                  search_id=search_id, link_id=payment["id"], phone=phone)
        await send_message(phone, get_message(GENERIC_ERROR, lang))
        return

    temp_data["payment_link_id"] = payment["id"]
    temp_data["payment_link_url"] = payment["short_url"]
    temp_data["_pending_worker_ids"] = [w.get("id") for w in workers if w.get("id")]

    await update_conversation_state(phone, "EMPLOYER_AWAITING_PAYMENT", temp_data)

    price_display = (
        f"{search_price_paise / 100:.2f}"
        if search_price_paise % 100
        else str(search_price_paise // 100)
    )

    await send_message(phone, get_message(EMPLOYER_CONFIRM_AND_PAY, lang,
                                           count=len(workers),
                                           skill=skill_display,
                                           area=location_display,
                                           payment_link=payment["short_url"],
                                           price=price_display))

    track(phone, analytics.EMPLOYER_PAYMENT_LINK_SENT, {
        "amount": search_price_paise, "workers_available": len(workers)
    })


async def handle_employer_awaiting_payment(phone: str, text: str, temp_data: dict) -> None:
    """EMPLOYER_AWAITING_PAYMENT: Remind them to pay or allow cancel."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if is_negative(cleaned):
        for stale_key in ("payment_link_id", "payment_link_url", "search_id", "_pending_worker_ids"):
            temp_data.pop(stale_key, None)
        await update_conversation_state(phone, "EMPLOYER_QUERY", temp_data)
        await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
        return

    payment_url = temp_data.get("payment_link_url", "")
    await send_message(phone, get_message(EMPLOYER_PAYMENT_PENDING, lang,
                                           payment_link=payment_url))


async def handle_employer_payment_complete(phone: str, temp_data: dict,
                                            max_results: int = 5,
                                            similarity_threshold: float = 0.65,
                                            geo_max_radius_km: float = 15.0,
                                            update_convo_state: bool = True,
                                            convo_temp_data: dict | None = None) -> bool:
    """Called after payment confirmation — send results. Returns True iff delivered."""
    lang = _get_lang(temp_data)
    canonical = temp_data.get("canonical_skill", "")
    city = temp_data.get("city", "")
    area = temp_data.get("area", "")
    search_id = temp_data.get("search_id", "")

    exclude_ids = temp_data.get("_shown_worker_ids") or []

    workers = await find_workers(
        skill_query=canonical,
        area=area,
        city=city,
        max_results=max_results,
        similarity_threshold=similarity_threshold,
        preferred_language=temp_data.get("preferred_language"),
        preferred_gender=temp_data.get("preferred_gender"),
        verified_only=bool(temp_data.get("verified_only")),
        geo_max_radius_km=geo_max_radius_km,
        exclude_worker_ids=exclude_ids,
    )

    # Deliver BEFORE marking results_sent / inserting leads so transient send
    # failures remain retryable via Razorpay webhook retries.
    results_msg = format_results_message(workers, lang, include_header=False)
    header = get_message(EMPLOYER_PAYMENT_DONE, lang)
    sent = await send_message(phone, f"{header}\n\n{results_msg}")
    if not sent:
        log_error(logger, "Failed to send paid search results",
                  phone=phone, search_id=search_id)
        return False

    if workers:
        await _send_worker_media(phone, workers)

    if search_id:
        upd_payload = {
            "paid": True,
            "results_sent": len(workers),
            "results_data": json.dumps(serialize_results(workers)),
        }
        if not await update_search(search_id, upd_payload):
            if not await update_search(search_id, upd_payload):
                log_error(logger, "CRITICAL: Failed to persist paid delivery marker after send",
                          search_id=search_id, phone=phone)

    delivered_ids = [w.get("id") for w in workers if w.get("id")]
    merged = list(exclude_ids) + [i for i in delivered_ids if i not in exclude_ids]
    temp_data["_shown_worker_ids"] = merged
    temp_data.pop("_pending_worker_ids", None)

    lead_rows = _build_lead_rows(
        workers, search_id=search_id, employer_phone=phone,
        skill=canonical, area=area, city=city,
    )
    if lead_rows:
        try:
            await create_worker_leads(lead_rows)
        except Exception as e:
            log_error(logger, "Failed to create worker leads (paid path)", error=str(e))

    if update_convo_state:
        await upsert_conversation(phone, "EMPLOYER_COMPLETE", temp_data, user_type="employer")
    elif isinstance(convo_temp_data, dict):
        # User moved on to a different flow while paying — keep their active state intact.
        convo_temp_data["_shown_worker_ids"] = merged
        from integrations.supabase_client import get_conversation
        cur = await get_conversation(phone)
        if cur:
            await update_conversation_state(phone, cur.get("state", "IDLE"), convo_temp_data)

    track(phone, analytics.EMPLOYER_RESULTS_SENT, {
        "count": len(workers), "skill": canonical, "city": city
    })
    log_info(logger, "Paid search results sent", phone=phone,
             results=len(workers), skill=canonical, city=city)
    return True


# ─── No-Workers Follow-Up ────────────────────────────────────

async def handle_employer_no_workers_followup(phone: str, text: str, temp_data: dict,
                                                search_price_paise: int = 2000,
                                                max_results: int = 5,
                                                app_base_url: str = "",
                                                payment_enabled: bool = True,
                                                geo_max_radius_km: float = 15.0,
                                                similarity_threshold: float = 0.65) -> None:
    """EMPLOYER_NO_WORKERS_FOLLOWUP: search returned zero. Offer notify-me or new search."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if is_affirmative(cleaned):
        notify_skill = temp_data.get("notify_skill") or temp_data.get("canonical_skill", "")
        notify_city = temp_data.get("notify_city") or temp_data.get("city", "")
        notify_area = temp_data.get("notify_area") or temp_data.get("area", "")
        skill_display = get_canonical_display_name(notify_skill)

        notify_rec = await create_search({
            "employer_phone": phone,
            "skill_query": temp_data.get("skill_raw", notify_skill),
            "canonical_skill": notify_skill,
            "area": notify_area,
            "city": notify_city,
            "preferred_language": temp_data.get("preferred_language"),
            "preferred_gender": temp_data.get("preferred_gender"),
            "verified_only": bool(temp_data.get("verified_only")),
            "job_type": temp_data.get("job_type"),
            "amount_paise": 0,
            "paid": False,
            "waived": True,
            "results_sent": 0,
            "followup_sent": "pending_notify",
        })
        if not notify_rec:
            log_error(logger, "Failed to persist notify-me request",
                      phone=phone, skill=notify_skill, city=notify_city)
            await send_message(phone, get_message(GENERIC_ERROR, lang))
            return

        track(phone, analytics.EMPLOYER_NOTIFY_REQUESTED, {
            "skill": notify_skill, "city": notify_city, "area": notify_area
        })

        await send_message(phone, get_message(EMPLOYER_NOTIFY_REGISTERED, lang,
                                               skill=skill_display))
        await update_conversation_state(phone, "EMPLOYER_COMPLETE", temp_data)
        return

    if is_negative(cleaned):
        for stale_key in ("payment_link_id", "payment_link_url", "search_id",
                          "_pending_worker_ids", "notify_skill", "notify_city", "notify_area"):
            temp_data.pop(stale_key, None)
        await update_conversation_state(phone, "EMPLOYER_QUERY", temp_data)
        await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
        return

    await update_conversation_state(phone, "EMPLOYER_QUERY", temp_data)
    await handle_employer_query(
        phone, cleaned, temp_data,
        search_price_paise=search_price_paise,
        max_results=max_results,
        app_base_url=app_base_url,
        payment_enabled=payment_enabled,
        geo_max_radius_km=geo_max_radius_km,
        similarity_threshold=similarity_threshold,
    )


# ─── 24h Follow-Up Reply ─────────────────────────────────────

async def handle_employer_followup_reply(phone: str, text: str, temp_data: dict,
                                           search_price_paise: int = 2000,
                                           max_results: int = 5,
                                           app_base_url: str = "",
                                           payment_enabled: bool = True,
                                           geo_max_radius_km: float = 15.0,
                                           similarity_threshold: float = 0.65) -> None:
    """EMPLOYER_FOLLOWUP_REPLY: classifies the employer's response to the 24h check-in."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)
    search_id = temp_data.get("_followup_search_id") or ""

    if is_affirmative(cleaned):
        if search_id and not await mark_search_followup(search_id, "positive"):
            log_warning(logger, "Failed to mark followup positive", search_id=search_id)
        track(phone, analytics.EMPLOYER_FOLLOWUP_POSITIVE, {"search_id": search_id})

        # Rating loop: ask which worker they hired, then a 1-5 score.
        rate_workers = await _load_rateable_workers(search_id)
        if rate_workers:
            temp_data["_rate_workers"] = rate_workers
            temp_data["_rate_search_id"] = search_id
            temp_data.pop("_followup_search_id", None)
            worker_list = "\n".join(
                f"{i}. {w.get('name', 'Worker')}"
                for i, w in enumerate(rate_workers, 1)
            )
            await update_conversation_state(phone, "EMPLOYER_RATE_PICK", temp_data)
            await send_message(phone, get_message(RATE_PICK_WORKER, lang,
                                                   worker_list=worker_list))
            return

        await send_message(phone, get_message(EMPLOYER_FOLLOWUP_POSITIVE_REPLY, lang))
        temp_data.pop("_followup_search_id", None)
        await update_conversation_state(phone, "EMPLOYER_COMPLETE", temp_data)
        return

    if is_negative(cleaned):
        if search_id and not await mark_search_followup(search_id, "retry"):
            log_warning(logger, "Failed to mark followup retry", search_id=search_id)
        track(phone, analytics.EMPLOYER_FOLLOWUP_RETRY, {"search_id": search_id})
        await send_message(phone, get_message(EMPLOYER_FOLLOWUP_RETRY_REPLY, lang))
        preserved = {
            "language": lang,
            "intent": "employer",
            "_shown_worker_ids": temp_data.get("_shown_worker_ids") or [],
            "_free_retry": True,
        }
        if temp_data.get("_is_worker"):
            preserved["_is_worker"] = True
        await update_conversation_state(phone, "EMPLOYER_QUERY", preserved)
        return

    if search_id and not await mark_search_followup(search_id, "retry"):
        log_warning(logger, "Failed to mark followup retry", search_id=search_id)
    track(phone, analytics.EMPLOYER_FOLLOWUP_RETRY, {
        "search_id": search_id, "free_text": True
    })
    preserved = {
        "language": lang,
        "intent": "employer",
        "_shown_worker_ids": temp_data.get("_shown_worker_ids") or [],
        "_free_retry": True,
    }
    if temp_data.get("_is_worker"):
        preserved["_is_worker"] = True
    await update_conversation_state(phone, "EMPLOYER_QUERY", preserved)
    await handle_employer_query(
        phone, cleaned, preserved,
        search_price_paise=search_price_paise,
        max_results=max_results,
        app_base_url=app_base_url,
        payment_enabled=payment_enabled,
        geo_max_radius_km=geo_max_radius_km,
        similarity_threshold=similarity_threshold,
    )


# ─── Worker Ratings ──────────────────────────────────────────

async def _load_rateable_workers(search_id: str) -> list[dict]:
    """Load the delivered worker list from the search's stored results."""
    if not search_id:
        return []
    try:
        search = await get_search(search_id)
        if not search:
            return []
        raw = search.get("results_data")
        if isinstance(raw, str):
            raw = json.loads(raw)
        if not isinstance(raw, list):
            return []
        return [
            {"id": w.get("id"), "phone": w.get("phone"),
             "name": w.get("name", "Worker")}
            for w in raw if w.get("phone")
        ]
    except Exception as e:
        log_error(logger, "Failed to load rateable workers",
                  search_id=search_id, error=str(e))
        return []


async def handle_employer_rate_pick(phone: str, text: str, temp_data: dict) -> None:
    """EMPLOYER_RATE_PICK: employer picks which worker they hired (by number)."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)
    rate_workers = temp_data.get("_rate_workers") or []

    choice = extract_number(cleaned) if cleaned else None
    if choice is not None and rate_workers and 1 <= choice <= len(rate_workers):
        picked = rate_workers[choice - 1]
        temp_data["_rate_picked"] = picked
        await update_conversation_state(phone, "EMPLOYER_RATE_SCORE", temp_data)
        await send_message(phone, get_message(RATE_ASK_SCORE, lang,
                                               name=picked.get("name", "Worker")))
        return

    # SKIP / anything else — thank and finish.
    temp_data.pop("_rate_workers", None)
    temp_data.pop("_rate_search_id", None)
    await update_conversation_state(phone, "EMPLOYER_COMPLETE", temp_data)
    await send_message(phone, get_message(EMPLOYER_FOLLOWUP_POSITIVE_REPLY, lang))


async def handle_employer_rate_score(phone: str, text: str, temp_data: dict) -> None:
    """EMPLOYER_RATE_SCORE: employer sends a 1-5 rating for the picked worker."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)
    picked = temp_data.get("_rate_picked") or {}
    search_id = temp_data.get("_rate_search_id") or ""

    score = extract_number(cleaned) if cleaned else None
    if score is not None and 1 <= score <= 5 and picked.get("phone"):
        rated = await create_rating(
            search_id=search_id or None,
            employer_phone=phone,
            worker_id=picked.get("id"),
            worker_phone=picked["phone"],
            rating=score,
        )
        if rated:
            track(phone, analytics.EMPLOYER_RATING_SUBMITTED, {
                "worker_phone": picked["phone"], "rating": score,
                "search_id": search_id,
            })
        else:
            log_warning(logger, "Rating insert skipped or failed",
                        search_id=search_id, worker=picked["phone"])
        msg = get_message(RATE_THANKS, lang)
    else:
        # Unparseable — don't nag, just thank and move on.
        msg = get_message(EMPLOYER_FOLLOWUP_POSITIVE_REPLY, lang)

    temp_data.pop("_rate_picked", None)
    temp_data.pop("_rate_workers", None)
    temp_data.pop("_rate_search_id", None)
    await update_conversation_state(phone, "EMPLOYER_COMPLETE", temp_data)
    await send_message(phone, msg)


# ─── Multi-Search Session ────────────────────────────────────

async def handle_employer_search_again(phone: str, text: str, temp_data: dict,
                                         search_price_paise: int = 2000,
                                         max_results: int = 5,
                                         app_base_url: str = "",
                                         payment_enabled: bool = True,
                                         geo_max_radius_km: float = 15.0,
                                         similarity_threshold: float = 0.65) -> None:
    """EMPLOYER_SEARCH_AGAIN: after a successful delivery, the employer can start another search."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)
    lower = cleaned.lower()

    if lower in ("menu", "main", "back"):
        from bot.messages import WELCOME_LANGUAGE_SELECT
        await upsert_conversation(phone, "LANGUAGE_SELECTED", {"language": lang},
                                   user_type=None)
        await send_message(phone, WELCOME_LANGUAGE_SELECT)
        return

    if lower in ("new", "nayi", "naya", "fresh", "navi"):
        preserved = {
            "language": lang,
            "intent": "employer",
            "_shown_worker_ids": temp_data.get("_shown_worker_ids") or [],
        }
        if temp_data.get("_is_worker"):
            preserved["_is_worker"] = True
        await update_conversation_state(phone, "EMPLOYER_QUERY", preserved)
        await send_message(phone, get_message(EMPLOYER_ASK_QUERY, lang))
        return

    preserved = {
        "language": lang,
        "intent": "employer",
        "_shown_worker_ids": temp_data.get("_shown_worker_ids") or [],
        "_search_price_paise": temp_data.get("_search_price_paise", search_price_paise),
        "_max_results": temp_data.get("_max_results", max_results),
        "_app_base_url": temp_data.get("_app_base_url", app_base_url),
        "_payment_enabled": temp_data.get("_payment_enabled", payment_enabled),
        "_geo_max_radius_km": temp_data.get("_geo_max_radius_km", geo_max_radius_km),
        "_similarity_threshold": temp_data.get("_similarity_threshold", similarity_threshold),
    }
    if temp_data.get("_is_worker"):
        preserved["_is_worker"] = True
    await update_conversation_state(phone, "EMPLOYER_QUERY", preserved)
    await handle_employer_query(
        phone, cleaned, preserved,
        search_price_paise=search_price_paise,
        max_results=max_results,
        app_base_url=app_base_url,
        payment_enabled=payment_enabled,
        geo_max_radius_km=geo_max_radius_km,
        similarity_threshold=similarity_threshold,
    )