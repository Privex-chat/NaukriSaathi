"""
Simplified worker registration state machine.
Reduces registration from 10+ messages to 3-4 by using aggressive entity extraction.

Flow:
  1. WORKER_INTRO    → Ask name + what they do + where (ONE message)
  2. WORKER_DETAILS  → Ask ONLY what's missing (experience, languages) in ONE message
  3. WORKER_CONFIRM  → Show summary, confirm
  4. WORKER_COMPLETE → Done

v1.3: Added Punjabi and Marathi language support to all message templates.
"""

import asyncio
import json
import time
import uuid
from datetime import datetime, timezone
from bot.messages import (
    get_message, GENERIC_ERROR, UPDATE_STARTED,
    WORKER_MEDIA_ASK, WORKER_MEDIA_PHOTO_SAVED, WORKER_MEDIA_VOICE_SAVED,
    WORKER_MEDIA_DONE,
    WORKER_ADD_SKILL_ASK, WORKER_SKILL_ADDED_OK, WORKER_SKILL_ALREADY_HAVE,
    WORKER_SKILLS_MAXED, WORKER_SKILL_RETRY,
    WORKER_PHOTO_REPLACE_CONFIRM, WORKER_VOICE_REPLACE_CONFIRM,
    WORKER_MEDIA_KEPT_OLD, WORKER_MEDIA_LIMIT,
    WORKER_PENDING_REVIEW,
    REPORT_PICK_EMPLOYER, REPORT_NO_LEADS, REPORT_ASK_REASON,
    REPORT_SAVED, REPORT_CANCELLED,
    VERIFY_ASK_ID, VERIFY_RECEIVED, VERIFY_NEED_IMAGE,
    VERIFY_ALREADY_VERIFIED, VERIFY_ALREADY_PENDING,
    NOTIFY_WORKER_JOINED,
)
from intelligence.entity_extractor import extract_entities
from intelligence.skills_taxonomy import (
    resolve_skill, get_canonical_display_name, get_disambiguation_options,
)
from intelligence.embedding_service import embed_worker_profile
from intelligence.geo_service import geocode
from integrations.supabase_client import (
    update_conversation_state, upsert_conversation,
    create_worker, get_worker_by_phone,
    update_worker, update_worker_embedding, update_worker_geo,
    clear_worker_ping,
    upload_worker_media, upload_verification_id, set_verification_pending,
    delete_media_object, VERIFICATION_BUCKET,
    get_pending_notify_searches, mark_search_followup, get_user_language,
    get_recent_lead_employers, create_employer_report,
)
from utils.phone import normalise_phone, mask_phone
from integrations.whatsapp import send_message
from utils.text import clean_text, extract_number, is_affirmative, is_negative
from utils.request_guard import LLMBudgetExceededError
from utils.logger import get_logger, log_info, log_error, log_warning
from utils.analytics import track
from utils.profile_score import get_completeness_nudge
import utils.analytics as analytics

logger = get_logger("bot.worker_flow_v2")
_bg_tasks: set[asyncio.Task] = set()


def _track_bg_task(coro) -> None:
    task = asyncio.create_task(coro)
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)


def _get_lang(temp_data: dict) -> str:
    return temp_data.get("language", "hinglish")


# ─── Message templates ──────────────────────────────────────

WORKER_INTRO_ASK = {
    "hindi": (
        "बढ़िया! चलिए आपको रजिस्टर करते हैं।\n\n"
        "बस एक message में बताओ:\n"
        "• आपका नाम\n"
        "• क्या काम करते हो\n"
        "• किस area/city में काम करते हो\n\n"
        "जैसे: \"मेरा नाम रमेश है, plumber हूँ, Sector 17 Chandigarh\"\n\n"
        "Voice note भी भेज सकते हो।"
    ),
    "english": (
        "Great! Let's get you registered.\n\n"
        "Tell me in one message:\n"
        "• Your name\n"
        "• What work you do\n"
        "• Which area/city you work in\n\n"
        "Example: \"I'm Ramesh, plumber, Sector 17 Chandigarh\"\n\n"
        "You can also send a voice note."
    ),
    "hinglish": (
        "Badhiya! Chalo register karte hain.\n\n"
        "Bas ek message mein batao:\n"
        "• Aapka naam\n"
        "• Kya kaam karte ho\n"
        "• Kis area/city mein kaam karte ho\n\n"
        "Jaise: \"Mera naam Ramesh hai, plumber hoon, Sector 17 Chandigarh\"\n\n"
        "Voice note bhi bhej sakte ho."
    ),
    "punjabi": (
        "Badhiya! Chalo register karte haan.\n\n"
        "Bas ik message vich dasso:\n"
        "• Apna naam\n"
        "• Ki kaam karda/kardi hai\n"
        "• Kis area/city vich kaam karda/kardi hai\n\n"
        "Jaise: \"Mera naam Ramesh hai, plumber haan, Sector 17 Chandigarh\"\n\n"
        "Voice note vi bhej sakde ho."
    ),
    "marathi": (
        "छान! आता नोंदणी करूया.\n\n"
        "फक्त एका message मध्ये सांगा:\n"
        "• तुमचे नाव\n"
        "• कोणते काम करता\n"
        "• कोणत्या area/city मध्ये काम करता\n\n"
        "उदा: \"माझं नाव रमेश आहे, plumber आहे, Sector 17 Chandigarh\"\n\n"
        "Voice note पण पाठवू शकता."
    ),
}

WORKER_FILL_MISSING = {
    "hindi": "बस {missing_text} बताओ:",
    "english": "Just tell me {missing_text}:",
    "hinglish": "Bas {missing_text} batao:",
    "punjabi": "Bas {missing_text} dasso:",
    "marathi": "फक्त {missing_text} सांगा:",
}

WORKER_CONFIRM_SUMMARY = {
    "hindi": (
        "{name}\n"
        "{skill}\n"
        "{area}, {city}\n"
        "{experience} साल अनुभव\n"
        "{languages}\n"
        "{gender}\n\n"
        "सब सही है? HA भेजो\n"
        "कुछ बदलना है? बताओ क्या बदलना है"
    ),
    "english": (
        "{name}\n"
        "{skill}\n"
        "{area}, {city}\n"
        "{experience} years experience\n"
        "{languages}\n"
        "{gender}\n\n"
        "All correct? Send HA\n"
        "Need to change something? Tell me what to change"
    ),
    "hinglish": (
        "{name}\n"
        "{skill}\n"
        "{area}, {city}\n"
        "{experience} saal experience\n"
        "{languages}\n"
        "{gender}\n\n"
        "Sab sahi hai? HA bhejo\n"
        "Kuch badalna hai? Batao kya badalna hai"
    ),
    "punjabi": (
        "{name}\n"
        "{skill}\n"
        "{area}, {city}\n"
        "{experience} saal experience\n"
        "{languages}\n"
        "{gender}\n\n"
        "Sab sahi hai? HA bhejo\n"
        "Kuch badalna hai? Dasso ki badalna hai"
    ),
    "marathi": (
        "{name}\n"
        "{skill}\n"
        "{area}, {city}\n"
        "{experience} वर्षे अनुभव\n"
        "{languages}\n"
        "{gender}\n\n"
        "सर्व बरोबर आहे? HA पाठवा\n"
        "काही बदलायचे आहे? सांगा काय बदलायचे आहे"
    ),
}

WORKER_COMPLETE_MSG = {
    "hindi": (
        "बधाई हो {name} जी! रजिस्ट्रेशन हो गया!\n\n"
        "जब भी आपके area में कोई {skill} ढूंढेगा, आपका नंबर मिलेगा।\n\n"
        "Commands:\n"
        "• PAUSE — लिस्टिंग रोकें\n"
        "• RESUME — लिस्टिंग चालू करें\n"
        "• UPDATE — जानकारी बदलें\n"
        "• HI — मेन मेनू"
    ),
    "english": (
        "Congratulations {name}! Registration complete!\n\n"
        "Whenever someone in your area searches for {skill}, they'll get your number.\n\n"
        "Commands:\n"
        "• PAUSE — Pause your listing\n"
        "• RESUME — Resume your listing\n"
        "• UPDATE — Update your info\n"
        "• HI — Main menu"
    ),
    "hinglish": (
        "Badhai ho {name}! Registration complete!\n\n"
        "Jab bhi aapke area mein koi {skill} dhundhega, aapka number milega.\n\n"
        "Commands:\n"
        "• PAUSE — Listing rok do\n"
        "• RESUME — Listing chalu karo\n"
        "• UPDATE — Info badlo\n"
        "• HI — Main menu"
    ),
    "punjabi": (
        "Vadhai ho {name}! Registration ho gayi!\n\n"
        "Jad vi tere area vich koi {skill} labhe, tera number milega.\n\n"
        "Commands:\n"
        "• PAUSE — Listing rok do\n"
        "• RESUME — Listing chalu karo\n"
        "• UPDATE — Info badlo\n"
        "• HI — Main menu"
    ),
    "marathi": (
        "अभिनंदन {name}! नोंदणी पूर्ण झाली!\n\n"
        "जेव्हाही तुमच्या भागात कोणी {skill} शोधेल, त्यांना तुमचा नंबर मिळेल.\n\n"
        "Commands:\n"
        "• PAUSE — नोंदणी थांबवा\n"
        "• RESUME — नोंदणी सुरू करा\n"
        "• UPDATE — माहिती बदला\n"
        "• HI — मुख्य menu"
    ),
}

WORKER_SKILL_UNCLEAR = {
    "hindi": "भाई कौनसा काम करते हो? चुनें:",
    "english": "Which type of work do you do? Choose:",
    "hinglish": "Bhai kaunsa kaam karte ho? Choose karo:",
    "punjabi": "Yaar ki kaam karda/kardi hai? Choose karo:",
    "marathi": "भाऊ, कोणते काम करतो/करते? निवडा:",
}


# ─── State Handlers ─────────────────────────────────────────

async def handle_worker_intro(phone: str, text: str, temp_data: dict) -> None:
    """
    WORKER_INTRO: The worker sends a free-form message describing themselves.
    Extract everything possible, then move to fill-missing or confirm.
    """
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if not cleaned or len(cleaned) < 2:
        await send_message(phone, get_message(WORKER_INTRO_ASK, lang))
        return

    try:
        extracted = await extract_entities(cleaned)
    except LLMBudgetExceededError:
        raise
    except Exception as e:
        log_error(logger, "Entity extraction failed", error=str(e))
        extracted = {
            "name": None, "canonical_skill": None, "skill_raw": cleaned,
            "area": None, "city": None, "experience_years": None,
            "languages": [], "confidence": "low",
        }

    # Resolve skill
    canonical = extracted.get("canonical_skill")
    if canonical:
        resolved = resolve_skill(canonical)
        if resolved:
            canonical = resolved
    if not canonical:
        canonical = resolve_skill(cleaned)

    # Store what we got
    if extracted.get("name"):
        temp_data["name"] = extracted["name"]
    if canonical:
        temp_data["canonical_skill"] = canonical
        temp_data["skill_raw"] = extracted.get("skill_raw", cleaned)
    if extracted.get("area"):
        temp_data["area"] = extracted["area"]
    if extracted.get("city"):
        temp_data["city"] = extracted["city"]
    if extracted.get("experience_years") is not None:
        temp_data["experience_years"] = extracted["experience_years"]
    if extracted.get("languages"):
        temp_data["languages"] = extracted["languages"]
    if extracted.get("gender") in ("male", "female"):
        temp_data["gender"] = extracted["gender"]

    # Handle ambiguous skill
    if not canonical or extracted.get("confidence") == "low":
        if not canonical:
            # True taxonomy miss — feeds the unmatched-terms admin view.
            track(phone, analytics.WORKER_SKILL_UNRESOLVED, {"term": cleaned[:80]})
        options = get_disambiguation_options()
        menu = get_message(WORKER_SKILL_UNCLEAR, lang) + "\n\n"
        for i, opt in enumerate(options, 1):
            menu += f"{i}. {opt['label']}\n"
        menu += f"{len(options) + 1}. " + get_message({
            "hindi": "कुछ और — बताओ क्या करते हो",
            "english": "Something else — describe your work",
            "hinglish": "Kuch aur — batao kya karte ho",
            "punjabi": "Hor kuch — dasso ki karda/kardi hai",
            "marathi": "आणखी काही — सांगा तुम्ही काय करता",
        }, lang)

        temp_data["_awaiting_disambiguation"] = True
        await update_conversation_state(phone, "WORKER_INTRO", temp_data)
        await send_message(phone, menu)
        return

    await _route_after_extraction(phone, temp_data)


async def handle_worker_disambiguation(phone: str, text: str, temp_data: dict) -> None:
    """Handle disambiguation menu response within WORKER_INTRO state."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if cleaned.isdigit():
        choice = int(cleaned)
        options = get_disambiguation_options()
        if 1 <= choice <= len(options):
            selected = options[choice - 1]
            temp_data["canonical_skill"] = selected["key"]
            temp_data["skill_raw"] = selected["label"]
            temp_data.pop("_awaiting_disambiguation", None)
            await _route_after_extraction(phone, temp_data)
            return
        elif choice == len(options) + 1:
            temp_data.pop("_awaiting_disambiguation", None)
            await send_message(phone, get_message({
                "hindi": "ठीक है, अपने काम के बारे में बताओ:",
                "english": "OK, describe your work:",
                "hinglish": "Theek hai, apne kaam ke baare mein batao:",
                "punjabi": "Theek hai, apne kaam bare dasso:",
                "marathi": "ठीक आहे, तुमच्या कामाबद्दल सांगा:",
            }, lang))
            return

    temp_data.pop("_awaiting_disambiguation", None)
    await handle_worker_intro(phone, text, temp_data)


async def _route_after_extraction(phone: str, temp_data: dict) -> None:
    """Decide next step based on what data we have vs what's missing."""
    lang = _get_lang(temp_data)

    has_name = bool(temp_data.get("name"))
    has_skill = bool(temp_data.get("canonical_skill"))
    has_area = bool(temp_data.get("area"))
    has_city = bool(temp_data.get("city"))
    has_exp = temp_data.get("experience_years") is not None
    has_languages = bool(temp_data.get("languages"))
    has_gender = temp_data.get("gender") in ("male", "female")

    missing_must = []
    missing_nice = []

    if not has_name:
        missing_must.append(get_message({
            "hindi": "नाम", "english": "name", "hinglish": "naam",
            "punjabi": "naam", "marathi": "नाव",
        }, lang))
    if not has_skill:
        missing_must.append(get_message({
            "hindi": "काम", "english": "work type", "hinglish": "kaam",
            "punjabi": "kaam", "marathi": "काम",
        }, lang))
    if not has_city:
        missing_must.append("city")

    if not has_area:
        missing_nice.append("area/mohalla")
    if not has_exp:
        missing_nice.append(get_message({
            "hindi": "अनुभव (कितने साल)", "english": "experience (years)",
            "hinglish": "experience (kitne saal)", "punjabi": "experience (kitne saal)",
            "marathi": "अनुभव (किती वर्षे)",
        }, lang))
    if not has_languages:
        missing_nice.append(get_message({
            "hindi": "भाषाएं", "english": "languages",
            "hinglish": "languages", "punjabi": "languages",
            "marathi": "भाषा",
        }, lang))
    if not has_gender:
        missing_nice.append(get_message({
            "hindi": "पुरुष या महिला (M/F)",
            "english": "male or female (M/F)",
            "hinglish": "male ya female (M/F)",
            "punjabi": "male ya female (M/F)",
            "marathi": "male की female (M/F)",
        }, lang))

    if missing_must:
        all_missing = missing_must + missing_nice
        missing_text = ", ".join(all_missing)
        await update_conversation_state(phone, "WORKER_DETAILS", temp_data)
        await send_message(phone, get_message(WORKER_FILL_MISSING, lang,
                                               missing_text=missing_text))
        return

    if missing_nice:
        missing_text = ", ".join(missing_nice)
        await update_conversation_state(phone, "WORKER_DETAILS", temp_data)

        hint = ""
        if not has_exp:
            hint += "\n" + get_message({
                "hindi": "(Experience: सिर्फ नंबर जैसे 5)",
                "english": "(Experience: just a number like 5)",
                "hinglish": "(Experience: sirf number jaise 5)",
                "punjabi": "(Experience: sirf number jaise 5)",
                "marathi": "(Experience: फक्त नंबर जसे 5)",
            }, lang)
        if not has_languages:
            hint += "\n" + get_message({
                "hindi": "(भाषाएं: जैसे Hindi, Punjabi, English)",
                "english": "(Languages: e.g. Hindi, Punjabi, English)",
                "hinglish": "(Languages: jaise Hindi, Punjabi, English)",
                "punjabi": "(Languages: jaise Punjabi, Hindi, English)",
                "marathi": "(भाषा: जसे Marathi, Hindi, English)",
            }, lang)

        msg = get_message(WORKER_FILL_MISSING, lang, missing_text=missing_text) + hint
        await send_message(phone, msg)
        return

    await _show_confirmation(phone, temp_data)


# Direct-answer tokens for the gender question — checked before the LLM
# result so a one-letter "M"/"F" reply always works.
_GENDER_TOKENS = {
    "m": "male", "male": "male", "aadmi": "male", "ladka": "male",
    "purush": "male", "mard": "male",
    "f": "female", "female": "female", "aurat": "female", "ladki": "female",
    "mahila": "female", "stri": "female",
}


def _parse_gender(cleaned: str) -> str | None:
    for token in cleaned.lower().split():
        if token in _GENDER_TOKENS:
            return _GENDER_TOKENS[token]
    return None


_KNOWN_LANG_TOKENS = {
    "hindi", "english", "punjabi", "marathi", "hinglish",
    "gujarati", "bengali", "tamil", "telugu", "kannada", "malayalam", "urdu",
    "haryanvi", "bhojpuri", "rajasthani", "odia", "oriya", "assamese", "nepali",
}


def _looks_like_non_value(text: str) -> bool:
    """True if text looks like a bare number, gender token, or language list (not a name/city)."""
    tokens = [t.strip(",.;:") for t in text.lower().split() if t.strip(",.;:")]
    if not tokens:
        return True
    if any(ch.isdigit() for ch in text):
        return True
    if extract_number(text) is not None:
        return True
    if all(t in _GENDER_TOKENS or t in _KNOWN_LANG_TOKENS for t in tokens):
        return True
    return False


async def handle_worker_details(phone: str, text: str, temp_data: dict) -> None:
    """
    WORKER_DETAILS: Collect whatever was missing.
    Try to extract structured data from their response.
    """
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if not cleaned:
        await _route_after_extraction(phone, temp_data)
        return

    try:
        extracted = await extract_entities(cleaned)
    except LLMBudgetExceededError:
        raise
    except Exception:
        extracted = {}

    if not temp_data.get("name"):
        if extracted.get("name"):
            temp_data["name"] = extracted["name"]
        elif not _looks_like_non_value(cleaned) and len(cleaned.split()) <= 3:
            temp_data["name"] = cleaned

    if not temp_data.get("canonical_skill"):
        skill = extracted.get("canonical_skill")
        if skill:
            resolved = resolve_skill(skill)
            temp_data["canonical_skill"] = resolved or skill
            temp_data["skill_raw"] = extracted.get("skill_raw", cleaned)

    if not temp_data.get("area") and extracted.get("area"):
        temp_data["area"] = extracted["area"]

    if not temp_data.get("city"):
        if extracted.get("city"):
            temp_data["city"] = extracted["city"]
        elif not _looks_like_non_value(cleaned) and len(cleaned.split()) <= 3:
            temp_data["city"] = cleaned

    if temp_data.get("experience_years") is None:
        exp = extracted.get("experience_years")
        if exp is None:
            exp = extract_number(cleaned)
        if exp is not None:
            temp_data["experience_years"] = exp

    if not temp_data.get("languages") and extracted.get("languages"):
        temp_data["languages"] = extracted["languages"]

    if temp_data.get("gender") not in ("male", "female"):
        gender = _parse_gender(cleaned) or (
            extracted.get("gender") if extracted.get("gender") in ("male", "female") else None
        )
        if gender:
            temp_data["gender"] = gender

    # Defaults
    if not temp_data.get("languages"):
        # Default to the user's UI language
        _default_lang_map = {
            "hindi": ["Hindi"], "english": ["English"],
            "hinglish": ["Hindi"], "punjabi": ["Punjabi"],
            "marathi": ["Marathi"],
        }
        temp_data["languages"] = _default_lang_map.get(lang, ["Hindi"])

    if temp_data.get("experience_years") is None:
        temp_data["experience_years"] = 0

    if temp_data.get("name") and temp_data.get("canonical_skill") and temp_data.get("city"):
        await _show_confirmation(phone, temp_data)
    else:
        await _route_after_extraction(phone, temp_data)


_GENDER_DISPLAY = {
    "male": {
        "hindi": "पुरुष (Male)", "english": "Male", "hinglish": "Male",
        "punjabi": "Male", "marathi": "पुरुष (Male)",
    },
    "female": {
        "hindi": "महिला (Female)", "english": "Female", "hinglish": "Female",
        "punjabi": "Female", "marathi": "महिला (Female)",
    },
}


async def _show_confirmation(phone: str, temp_data: dict) -> None:
    """Show the worker their profile summary and ask for confirmation."""
    lang = _get_lang(temp_data)

    skill_display = get_canonical_display_name(temp_data.get("canonical_skill", ""))
    area = temp_data.get("area", "N/A")
    city = temp_data.get("city", "")
    exp = temp_data.get("experience_years", 0) or 0
    languages = ", ".join(temp_data.get("languages", ["Hindi"]))

    gender = temp_data.get("gender")
    if gender in _GENDER_DISPLAY:
        gender_display = _GENDER_DISPLAY[gender].get(lang, gender.title())
    else:
        gender_display = get_message({
            "hindi": "पुरुष/महिला? — बताओ", "english": "Male/Female? — tell me",
            "hinglish": "Male/Female? — batao", "punjabi": "Male/Female? — dasso",
            "marathi": "Male/Female? — सांगा",
        }, lang)

    msg = get_message(WORKER_CONFIRM_SUMMARY, lang,
                      name=temp_data.get("name", "Worker"),
                      skill=skill_display,
                      area=area,
                      city=city,
                      experience=exp,
                      languages=languages,
                      gender=gender_display)

    await update_conversation_state(phone, "WORKER_CONFIRM", temp_data)
    await send_message(phone, msg)


async def handle_worker_confirm(phone: str, text: str, temp_data: dict) -> None:
    """WORKER_CONFIRM: Confirm or edit the summary."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if is_affirmative(cleaned):
        await _save_worker_profile(phone, temp_data)
        return

    if is_negative(cleaned):
        await update_conversation_state(phone, "WORKER_INTRO", temp_data)
        await send_message(phone, get_message(WORKER_INTRO_ASK, lang))
        return

    # Fast path: a bare "male" / "F" / "aurat" answer needs no LLM call.
    quick_gender = _parse_gender(cleaned)
    if quick_gender and len(cleaned.split()) <= 2:
        temp_data["gender"] = quick_gender
        await _show_confirmation(phone, temp_data)
        return

    # They typed something — try to use it as a correction
    try:
        extracted = await extract_entities(cleaned)
    except LLMBudgetExceededError:
        raise
    except Exception:
        extracted = {}

    if extracted.get("name"):
        temp_data["name"] = extracted["name"]
    if extracted.get("canonical_skill"):
        resolved = resolve_skill(extracted["canonical_skill"])
        if resolved:
            temp_data["canonical_skill"] = resolved
            temp_data["skill_raw"] = extracted.get("skill_raw", cleaned)
    if extracted.get("area"):
        temp_data["area"] = extracted["area"]
    if extracted.get("city"):
        temp_data["city"] = extracted["city"]
    if extracted.get("experience_years") is not None:
        temp_data["experience_years"] = extracted["experience_years"]
    if extracted.get("languages"):
        temp_data["languages"] = extracted["languages"]
    if extracted.get("gender") in ("male", "female"):
        temp_data["gender"] = extracted["gender"]

    await _show_confirmation(phone, temp_data)


async def _save_worker_profile(phone: str, temp_data: dict) -> None:
    """Save worker to DB and send completion message."""
    lang = _get_lang(temp_data)

    canonical = temp_data.get("canonical_skill", "")

    existing = await get_worker_by_phone(phone)
    is_tombstone = bool(existing and existing.get("name") == "[DELETED]")

    # Preserve secondary skills across live updates only (never from tombstones) —
    # new/changed primary goes first, existing extras follow (capped at 3).
    skills = [canonical]
    if existing and not is_tombstone:
        for s in (existing.get("skills") or []):
            if s and s != canonical and s not in skills:
                skills.append(s)
    skills = skills[:3]

    worker_data = {
        "phone": phone,
        "name": temp_data.get("name", ""),
        "canonical_skill": canonical,
        "skill_raw": temp_data.get("skill_raw", ""),
        "skills": skills,
        "area": temp_data.get("area", ""),
        "city": temp_data.get("city", ""),
        "experience_years": temp_data.get("experience_years"),
        "languages": temp_data.get("languages", ["Hindi"]),
    }
    if temp_data.get("gender") in ("male", "female"):
        worker_data["gender"] = temp_data["gender"]

    was_paused = False
    if existing and not is_tombstone:
        # Update path: preserve is_active (paused stays paused), plus media,
        # verification, rating, approval, skill_tags, and service_radius.
        ok = await update_worker(phone, worker_data)
        if not ok:
            log_error(logger, "Failed to update worker", phone=phone)
            await send_message(phone, get_message(GENERIC_ERROR, lang))
            return
        await clear_worker_ping(phone)
        log_info(logger, "Worker profile updated", phone=phone)
        is_new_worker = False
        was_paused = not existing.get("is_active", True)
    elif is_tombstone:
        # Re-registration after STOP: reuse the tombstoned row (UNIQUE(phone))
        # as a fresh pending worker so it doesn't stay stuck inactive.
        now_iso = datetime.now(timezone.utc).isoformat()
        reset_data = {
            **worker_data,
            "is_active": True,
            "photo_url": None,
            "voice_intro_url": None,
            "verification_status": "none",
            "verification_id_url": None,
            "is_verified": False,
            "verified_at": None,
            "skill_tags": [],
            "service_radius": "nearby",
            "rating_sum": 0,
            "rating_count": 0,
            "last_pinged_at": None,
            "embedding": None,
            "approval_status": "pending",
            "approved_at": None,
            "created_at": now_iso,
            "gender": worker_data.get("gender"),
        }
        ok = await update_worker(phone, reset_data)
        if not ok:
            log_error(logger, "Failed to reinstate deleted worker", phone=phone)
            await send_message(phone, get_message(GENERIC_ERROR, lang))
            return
        log_info(logger, "Worker profile reinstated (pending approval)", phone=phone)
        is_new_worker = True
    else:
        worker_data["is_active"] = True
        worker_data["photo_url"] = None
        worker_data["skill_tags"] = []
        worker_data["service_radius"] = "nearby"
        # New bot registrations wait for admin approval before appearing
        # in search results (/admin/approvals).
        worker_data["approval_status"] = "pending"
        result = await create_worker(worker_data)
        if not result:
            log_error(logger, "Failed to create worker", phone=phone)
            await send_message(phone, get_message(GENERIC_ERROR, lang))
            return
        log_info(logger, "Worker profile created (pending approval)", phone=phone)
        is_new_worker = True

    # Ask for optional photo / voice intro next — but not on updates where
    # both are already on file (legacy or repeat updaters skip straight past).
    has_all_media = bool(existing and not is_tombstone and existing.get("photo_url")
                         and existing.get("voice_intro_url"))
    next_state = "WORKER_COMPLETE" if has_all_media else "WORKER_MEDIA"
    await update_conversation_state(phone, next_state, temp_data)

    skill_display = get_canonical_display_name(canonical)
    msg = get_message(WORKER_COMPLETE_MSG, lang,
                      name=temp_data.get("name", ""),
                      skill=skill_display)

    if is_new_worker:
        # Tell them their profile is under review before it goes live.
        msg += get_message(WORKER_PENDING_REVIEW, lang)
    elif was_paused:
        msg += "\n\n" + get_message({
            "hindi": "ध्यान दें: आपकी लिस्टिंग अभी रुकी हुई है। दोबारा चालू करने के लिए *RESUME* भेजें।",
            "english": "Note: Your listing is still paused. Send *RESUME* when you're ready to receive calls.",
            "hinglish": "Dhyan dein: Aapki listing abhi ruki hui hai. Dobara chalu karne ke liye *RESUME* bhejein.",
            "punjabi": "Dhyan deo: Tuhadi listing haje ruki hoi hai. Dobara chalu karan layi *RESUME* bhejo.",
            "marathi": "टीप: तुमची listing अजून थांबलेली आहे. पुन्हा सुरू करण्यासाठी *RESUME* पाठवा.",
        }, lang)

    try:
        nudge = get_completeness_nudge(worker_data, language=lang)
        if nudge:
            msg += nudge
    except Exception as e:
        log_error(logger, "Failed to build completeness nudge",
                  phone=phone, error=str(e))

    await send_message(phone, msg)
    if not has_all_media:
        await send_message(phone, get_message(WORKER_MEDIA_ASK, lang))

    track(phone, analytics.WORKER_REG_COMPLETED, {
        "skill": canonical,
        "city": temp_data.get("city", ""),
        "area": temp_data.get("area", ""),
        "gender": temp_data.get("gender"),
        "pending_approval": is_new_worker,
    })

    _track_bg_task(_generate_embedding_bg(phone, temp_data))
    _track_bg_task(_geocode_worker_bg(phone, temp_data))
    # Notify-me fulfillment fires at ADMIN APPROVAL time now — a pending
    # worker isn't searchable, so telling employers early would be a lie.


async def _generate_embedding_bg(phone: str, temp_data: dict) -> None:
    """Background: generate and store worker embedding (offloaded from event loop)."""
    try:
        embedding = await asyncio.to_thread(
            embed_worker_profile,
            name=temp_data.get("name"),
            skill=temp_data.get("skill_raw") or temp_data.get("canonical_skill"),
            area=temp_data.get("area"),
            city=temp_data.get("city"),
        )
        await update_worker_embedding(phone, embedding)
        log_info(logger, "Worker embedding generated", phone=phone)
    except Exception as e:
        log_error(logger, "Embedding generation failed", phone=phone, error=str(e))


async def _geocode_worker_bg(phone: str, temp_data: dict) -> None:
    """Background: geocode worker location."""
    try:
        coords = await geocode(temp_data.get("area", ""), temp_data.get("city", ""))
        if coords:
            lat, lng = coords
            await update_worker_geo(phone, lat, lng, temp_data.get("service_radius", "nearby"))
            log_info(logger, "Worker geocoded", phone=phone, lat=lat, lng=lng)
    except Exception as e:
        log_error(logger, "Geocoding failed", phone=phone, error=str(e))


async def notify_waiting_employers(worker_phone: str, skills: list[str],
                                    city: str) -> None:
    """
    Background: fulfil notify-me requests. When a worker becomes searchable
    (admin approval, or an approved worker adds a skill), message every
    employer who asked "tell me when a {skill} joins in {city}" whose
    saved preferences (gender, verified_only, language) match this worker.
    """
    try:
        skills = [s for s in (skills or []) if s]
        if not skills or not city:
            return
        canonical = skills[0]

        worker = await get_worker_by_phone(worker_phone)
        if not worker or worker.get("name") == "[DELETED]" or not worker.get("is_active", True):
            return
        worker_gender = (worker.get("gender") or "").lower().strip()
        worker_verified = worker.get("verification_status") == "verified"
        worker_langs = {
            l.lower().strip() for l in (worker.get("languages") or []) if isinstance(l, str)
        }

        searches = await get_pending_notify_searches(skills, city)
        notified_employers: set = set()
        for s in searches:
            employer_phone = s.get("employer_phone")
            if not employer_phone or employer_phone == worker_phone:
                continue
            # Honour saved employer preferences (B8).
            req_gender = (s.get("preferred_gender") or "").lower().strip()
            if req_gender and worker_gender != req_gender:
                continue
            if s.get("verified_only") and not worker_verified:
                continue
            req_lang = (s.get("preferred_language") or "").lower().strip()
            if req_lang and req_lang not in worker_langs:
                continue
            # One message per employer even if they saved multiple requests —
            # but mark every one of their matching rows as fulfilled.
            if employer_phone in notified_employers:
                if not await mark_search_followup(s["id"], "notified"):
                    log_warning(logger, "Failed to mark duplicate notify search notified",
                                search_id=s.get("id"))
                continue
            area = s.get("area") or s.get("city") or city
            employer_lang = await get_user_language(employer_phone)
            row_skill = s.get("canonical_skill") or canonical
            msg = get_message(NOTIFY_WORKER_JOINED, employer_lang,
                              skill=get_canonical_display_name(row_skill),
                              area=area)
            ok = await send_message(employer_phone, msg)
            if ok:
                notified_employers.add(employer_phone)
                if not await mark_search_followup(s["id"], "notified"):
                    log_warning(logger, "Failed to mark notify search notified",
                                search_id=s.get("id"))
                track(employer_phone, "employer_notify_fulfilled", {
                    "skill": row_skill, "city": city,
                })
                log_info(logger, "Notify-me fulfilled",
                         employer=employer_phone, skill=row_skill, city=city)
            await asyncio.sleep(1)  # gentle throttle
    except Exception as e:
        log_error(logger, "Notify-me fulfillment failed",
                  worker=worker_phone, error=str(e))


# ─── Media Collection (photo + voice intro) ─────────────────

# Max media uploads per session (temp_data lives ≤ 6h) — stops storage/
# bandwidth abuse while never blocking a genuine photo + voice + a retry.
_MEDIA_UPLOAD_CAP = 5
_MAX_IMAGE_BYTES = 5 * 1024 * 1024   # 5 MB
_MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB

_MEDIA_FIELDS = {"photo": "photo_url", "voice": "voice_intro_url"}


def _detect_media_format(data: bytes, expected_kind: str) -> tuple[str, str] | None:
    """
    Validate media size and magic bytes.
    Returns (ext, content_type) if valid, else None.
    """
    if not data:
        return None
    if expected_kind == "image":
        if len(data) > _MAX_IMAGE_BYTES:
            return None
        if data.startswith(b"\xff\xd8\xff"):
            return (".jpg", "image/jpeg")
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            return (".png", "image/png")
        if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return (".webp", "image/webp")
        return None
    if expected_kind == "audio":
        if len(data) > _MAX_AUDIO_BYTES:
            return None
        if data.startswith(b"OggS"):
            return (".ogg", "audio/ogg")
        if data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
            return (".mp3", "audio/mpeg")
        if len(data) >= 12 and data[4:8] == b"ftyp":
            return (".m4a", "audio/mp4")
        if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
            return (".wav", "audio/wav")
        return None
    return None


async def handle_worker_media(phone: str, text: str, temp_data: dict,
                               msg_type: str = "text",
                               media_bytes: bytes | None = None) -> None:
    """
    WORKER_MEDIA: optional photo / voice intro after registration, also
    re-entered via the PHOTO command.

    Rules:
      - Exactly ONE stored object per kind per worker — always the latest.
      - Replacing an existing photo/voice asks for confirmation first
        (new upload is staged; HA commits it and deletes the old object,
        anything else discards the staged object and keeps the old one).
      - Session upload cap stops media spam.
      - Once BOTH kinds are on file the step completes itself.
    """
    lang = _get_lang(temp_data)

    async def _finish(message_key=WORKER_MEDIA_DONE) -> None:
        await discard_staged_async(temp_data)
        await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
        await send_message(phone, get_message(message_key, lang))

    # ── Incoming media whose download failed ────────────────────
    if msg_type in ("image", "audio") and not media_bytes:
        log_error(logger, "Worker media download failed / empty bytes",
                  phone=phone, msg_type=msg_type)
        await send_message(phone, get_message(GENERIC_ERROR, lang))
        return

    # ── Incoming media (photo or voice) ─────────────────────────
    if msg_type in ("image", "audio") and media_bytes:
        uploads = int(temp_data.get("_media_uploads") or 0)
        if uploads >= _MEDIA_UPLOAD_CAP:
            track(phone, "worker_media_limit_hit")
            await _finish(WORKER_MEDIA_LIMIT)
            return

        kind = "photo" if msg_type == "image" else "voice"
        expected = "image" if kind == "photo" else "audio"
        detected = _detect_media_format(media_bytes, expected)
        if not detected:
            log_error(logger, "Rejected invalid or oversized worker media",
                      phone=phone, kind=kind, size=len(media_bytes))
            await send_message(phone, get_message(GENERIC_ERROR, lang))
            return
        ext, content_type = detected
        folder = "photos" if kind == "photo" else "voice"
        path = f"{folder}/{phone}_{int(time.time())}_{uuid.uuid4().hex[:8]}{ext}"
        url = await asyncio.to_thread(upload_worker_media, path, media_bytes, content_type)
        if not url:
            await send_message(phone, get_message(GENERIC_ERROR, lang))
            return

        # A newer upload supersedes any not-yet-confirmed staged one.
        await discard_staged_async(temp_data)
        temp_data["_media_uploads"] = uploads + 1

        worker = await get_worker_by_phone(phone)
        existing_url = (worker or {}).get(_MEDIA_FIELDS[kind])

        if existing_url:
            # Replacement — stage it and ask before overwriting.
            temp_data["_staged_media"] = {"kind": kind, "url": url}
            await update_conversation_state(phone, "WORKER_MEDIA", temp_data)
            confirm = (WORKER_PHOTO_REPLACE_CONFIRM if kind == "photo"
                       else WORKER_VOICE_REPLACE_CONFIRM)
            await send_message(phone, get_message(confirm, lang))
            return

        # First upload of this kind — save directly.
        ok = await update_worker(phone, {_MEDIA_FIELDS[kind]: url})
        if not ok:
            await asyncio.to_thread(delete_media_object, url)
            await send_message(phone, get_message(GENERIC_ERROR, lang))
            return
        track(phone, f"worker_{'photo' if kind == 'photo' else 'voice_intro'}_added")
        other_field = _MEDIA_FIELDS["voice" if kind == "photo" else "photo"]
        if worker and worker.get(other_field):
            await _finish()
        else:
            await update_conversation_state(phone, "WORKER_MEDIA", temp_data)
            saved = (WORKER_MEDIA_PHOTO_SAVED if kind == "photo"
                     else WORKER_MEDIA_VOICE_SAVED)
            await send_message(phone, get_message(saved, lang))
        return

    # ── Text while a replacement is staged ──────────────────────
    staged = temp_data.get("_staged_media")
    if staged and isinstance(staged, dict) and staged.get("url"):
        cleaned = clean_text(text)
        if is_affirmative(cleaned):
            kind = staged.get("kind", "photo")
            field = _MEDIA_FIELDS.get(kind, "photo_url")
            worker = await get_worker_by_phone(phone)
            old_url = (worker or {}).get(field)
            ok = await update_worker(phone, {field: staged["url"]})
            if not ok:
                await _finish(GENERIC_ERROR)
                return
            if old_url:
                await asyncio.to_thread(delete_media_object, old_url)   # exactly one copy — the latest
            temp_data.pop("_staged_media", None)
            track(phone, f"worker_{'photo' if kind == 'photo' else 'voice_intro'}_added",
                  {"replaced": True})
            await _finish()
        else:
            # Anything else keeps the old one; staged object is deleted.
            await _finish(WORKER_MEDIA_KEPT_OLD)
        return

    # ── Any other text (SKIP etc.) ends the media step ───────────
    await _finish()


async def discard_staged_async(temp_data: dict) -> None:
    """Remove a staged-but-unconfirmed media object off the event loop, if any."""
    staged = temp_data.pop("_staged_media", None)
    if staged and isinstance(staged, dict) and staged.get("url"):
        await asyncio.to_thread(delete_media_object, staged["url"])


# ─── Profile Update (prefilled) ──────────────────────────────

async def start_worker_update(phone: str, temp_data: dict) -> None:
    """
    Entry point for UPDATE (command / menu). Prefills temp_data from the
    existing worker row and jumps straight to the confirmation summary —
    the worker corrects only what changed instead of re-registering from
    scratch (which used to clobber unstated fields with defaults).
    """
    lang = _get_lang(temp_data)

    worker = await get_worker_by_phone(phone)
    if not worker or worker.get("name") == "[DELETED]":
        # Nothing to prefill — fresh registration.
        new_td = {"language": lang, "intent": "worker"}
        await upsert_conversation(phone, "WORKER_INTRO", new_td, user_type="worker")
        await send_message(phone, get_message(WORKER_INTRO_ASK, lang))
        return

    new_td = {
        "language": lang,
        "intent": "worker",
        "name": worker.get("name") or "",
        "canonical_skill": worker.get("canonical_skill") or "",
        "skill_raw": worker.get("skill_raw") or worker.get("canonical_skill") or "",
        "area": worker.get("area") or "",
        "city": worker.get("city") or "",
        "experience_years": worker.get("experience_years"),
        "languages": worker.get("languages") or [],
    }
    if worker.get("gender") in ("male", "female"):
        new_td["gender"] = worker["gender"]

    await upsert_conversation(phone, "WORKER_CONFIRM", new_td, user_type="worker")
    await send_message(phone, get_message(UPDATE_STARTED, lang))
    await _show_confirmation(phone, new_td)


# ─── Add Another Skill ───────────────────────────────────────

async def handle_worker_add_skill(phone: str, text: str, temp_data: dict) -> None:
    """
    WORKER_ADD_SKILL: append one more canonical skill to the worker's
    skills array (max 3 total). NAHI cancels; unresolvable input re-asks.
    """
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if not cleaned or is_negative(cleaned):
        await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
        await send_message(phone, get_message(WORKER_MEDIA_DONE, lang))
        return

    new_skill = resolve_skill(cleaned)
    if not new_skill:
        try:
            extracted = await extract_entities(cleaned)
            cand = extracted.get("canonical_skill")
            if cand:
                new_skill = resolve_skill(cand)
        except LLMBudgetExceededError:
            raise
        except Exception as e:
            log_error(logger, "Add-skill extraction failed", error=str(e))
    if not new_skill:
        await send_message(phone, get_message(WORKER_SKILL_RETRY, lang))
        return  # stay in state; NAHI exits

    worker = await get_worker_by_phone(phone)
    if not worker or worker.get("name") == "[DELETED]":
        await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
        await send_message(phone, get_message(GENERIC_ERROR, lang))
        return

    skills = [s for s in (worker.get("skills") or []) if s]
    primary = worker.get("canonical_skill")
    if primary and primary not in skills:
        skills.insert(0, primary)

    if new_skill in skills:
        await send_message(phone, get_message(WORKER_SKILL_ALREADY_HAVE, lang))
        return

    if len(skills) >= 3:
        display = " + ".join(get_canonical_display_name(s) for s in skills)
        await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
        await send_message(phone, get_message(WORKER_SKILLS_MAXED, lang,
                                               skills=display))
        return

    skills.append(new_skill)
    ok = await update_worker(phone, {"skills": skills})
    if not ok:
        log_error(logger, "Failed to save added skill", phone=phone, skill=new_skill)
        await send_message(phone, get_message(GENERIC_ERROR, lang))
        return
    track(phone, "worker_skill_added", {"skill": new_skill})

    display = "\n".join(f"• {get_canonical_display_name(s)}" for s in skills)
    await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
    await send_message(phone, get_message(WORKER_SKILL_ADDED_OK, lang,
                                           skills=display))

    # The new skill may fulfil waiting notify-me requests in this city —
    # only if this worker is already searchable (approved).
    if worker.get("approval_status") == "approved":
        _track_bg_task(notify_waiting_employers(
            phone, [new_skill], worker.get("city") or ""))


# ─── Employer Report (worker-side safety) ────────────────────

async def start_worker_report(phone: str, temp_data: dict) -> None:
    """
    REPORT command. Lists the employers who recently received this worker's
    number (masked, with skill + date) so they can pick who to report —
    or they can paste the caller's full number from their call log.
    """
    lang = _get_lang(temp_data)

    worker = await get_worker_by_phone(phone)
    if not worker or worker.get("name") == "[DELETED]":
        from bot.messages import NOT_REGISTERED
        await send_message(phone, get_message(NOT_REGISTERED, lang))
        return

    leads = await get_recent_lead_employers(phone)
    options = [
        {"phone": l.get("employer_phone"), "skill": l.get("skill"),
         "date": (l.get("created_at") or "")[:10]}
        for l in leads if l.get("employer_phone")
    ]
    temp_data["_report_options"] = options

    if options:
        listing = "\n".join(
            f"{i}. {mask_phone(o['phone'])} — "
            f"{get_canonical_display_name(o['skill']) if o['skill'] else 'kaam'}"
            f" ({o['date']})"
            for i, o in enumerate(options, 1)
        )
        msg = get_message(REPORT_PICK_EMPLOYER, lang, options=listing)
    else:
        msg = get_message(REPORT_NO_LEADS, lang)

    temp_data.setdefault("language", lang)
    await upsert_conversation(phone, "WORKER_REPORT_PICK", temp_data, user_type="worker")
    await send_message(phone, msg)
    track(phone, "worker_report_started")


async def handle_worker_report_pick(phone: str, text: str, temp_data: dict) -> None:
    """WORKER_REPORT_PICK: number from the list, a pasted phone, or NAHI."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)
    options = temp_data.get("_report_options") or []

    if not cleaned:
        temp_data.pop("_report_options", None)
        await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
        await send_message(phone, get_message(REPORT_CANCELLED, lang))
        return

    target_phone = None
    target_skill = None

    # Check numbered list pick BEFORE is_negative() because "2" is in is_negative().
    if cleaned.isdigit() and options and 1 <= int(cleaned) <= len(options):
        picked = options[int(cleaned) - 1]
        target_phone = picked.get("phone")
        target_skill = picked.get("skill")
    elif is_negative(cleaned):
        temp_data.pop("_report_options", None)
        await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
        await send_message(phone, get_message(REPORT_CANCELLED, lang))
        return
    else:
        # A pasted phone number (from their call log)
        candidate = normalise_phone(cleaned)
        if candidate:
            target_phone = candidate

    if not target_phone:
        # Neither a valid pick nor a number — re-show the prompt once.
        if options:
            listing = "\n".join(
                f"{i}. {mask_phone(o['phone'])} — "
                f"{get_canonical_display_name(o['skill']) if o['skill'] else 'kaam'}"
                f" ({o['date']})"
                for i, o in enumerate(options, 1)
            )
            await send_message(phone, get_message(REPORT_PICK_EMPLOYER, lang,
                                                   options=listing))
        else:
            await send_message(phone, get_message(REPORT_NO_LEADS, lang))
        return

    if target_phone == phone:
        # Can't report yourself — treat as cancel.
        temp_data.pop("_report_options", None)
        await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
        await send_message(phone, get_message(REPORT_CANCELLED, lang))
        return

    temp_data["_report_target"] = {"phone": target_phone, "skill": target_skill}
    temp_data.pop("_report_options", None)
    await update_conversation_state(phone, "WORKER_REPORT_REASON", temp_data)
    await send_message(phone, get_message(REPORT_ASK_REASON, lang))


async def handle_worker_report_reason(phone: str, text: str, temp_data: dict) -> None:
    """WORKER_REPORT_REASON: optional free-text reason, SKIP to omit."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)
    target = temp_data.get("_report_target") or {}

    if not target.get("phone"):
        # Shouldn't happen; recover gracefully.
        await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
        await send_message(phone, get_message(GENERIC_ERROR, lang))
        return

    reason = None
    if cleaned and cleaned.lower() != "skip" and not is_negative(cleaned):
        reason = cleaned[:500]

    ok = await create_employer_report(
        worker_phone=phone,
        employer_phone=target["phone"],
        skill=target.get("skill"),
        reason=reason,
    )
    if not ok:
        log_error(logger, "Failed to persist employer report",
                  worker=phone, employer=target["phone"])
        await send_message(phone, get_message(GENERIC_ERROR, lang))
        return
    track(phone, analytics.WORKER_REPORT_SUBMITTED, {
        "reported_phone": target["phone"], "has_reason": bool(reason),
    })

    temp_data.pop("_report_target", None)
    await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
    await send_message(phone, get_message(REPORT_SAVED, lang))


# ─── Verification Flow (trusted badge) ───────────────────────

async def start_worker_verification(phone: str, temp_data: dict) -> None:
    """Entry point for the VERIFY command. Checks current status first."""
    lang = _get_lang(temp_data)

    worker = await get_worker_by_phone(phone)
    if not worker or worker.get("name") == "[DELETED]":
        from bot.messages import NOT_REGISTERED
        await send_message(phone, get_message(NOT_REGISTERED, lang))
        return

    status = worker.get("verification_status") or "none"
    if status == "verified":
        await send_message(phone, get_message(VERIFY_ALREADY_VERIFIED, lang))
        return
    if status == "pending":
        await send_message(phone, get_message(VERIFY_ALREADY_PENDING, lang))
        return

    temp_data.setdefault("language", lang)
    await upsert_conversation(phone, "WORKER_VERIFY_ID", temp_data, user_type="worker")
    await send_message(phone, get_message(VERIFY_ASK_ID, lang))
    track(phone, "worker_verification_started")


async def handle_worker_verify_id(phone: str, text: str, temp_data: dict,
                                   msg_type: str = "text",
                                   media_bytes: bytes | None = None) -> None:
    """WORKER_VERIFY_ID: waiting for an ID photo."""
    lang = _get_lang(temp_data)
    cleaned = clean_text(text)

    if msg_type == "image" and not media_bytes:
        log_error(logger, "Verification ID download failed / empty bytes", phone=phone)
        await send_message(phone, get_message(GENERIC_ERROR, lang))
        return

    if msg_type == "image" and media_bytes:
        detected = _detect_media_format(media_bytes, "image")
        if not detected:
            log_error(logger, "Rejected invalid or oversized verification ID",
                      phone=phone, size=len(media_bytes))
            await send_message(phone, get_message(VERIFY_NEED_IMAGE, lang))
            return
        ext, content_type = detected
        # Stored in the PRIVATE bucket — path saved, never a public URL.
        path = f"{phone}/{int(time.time())}_{uuid.uuid4().hex[:8]}{ext}"
        stored = await asyncio.to_thread(upload_verification_id, path, media_bytes, content_type)
        if stored:
            ok = await set_verification_pending(phone, stored)
            if not ok:
                await asyncio.to_thread(delete_media_object, stored, VERIFICATION_BUCKET)
                log_error(logger, "Failed to mark verification pending", phone=phone)
                await send_message(phone, get_message(GENERIC_ERROR, lang))
                return
            await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
            await send_message(phone, get_message(VERIFY_RECEIVED, lang))
            track(phone, "worker_verification_submitted")
        else:
            await send_message(phone, get_message(GENERIC_ERROR, lang))
        return

    if is_negative(cleaned):
        await update_conversation_state(phone, "WORKER_COMPLETE", temp_data)
        await send_message(phone, get_message(WORKER_MEDIA_DONE, lang))
        return

    await send_message(phone, get_message(VERIFY_NEED_IMAGE, lang))