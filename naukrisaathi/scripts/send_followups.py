"""
Employer 24h Follow-Up — sends each paid employer a WhatsApp check-in
message around the 24-hour mark asking whether they found a good worker.

Invoked by cron once an hour. Steps:

    1. Fetch paid searches created 22–26 hours ago with followup_sent IS NULL.
    2. For each employer, build a personalized follow-up message.
    3. Transition their conversation to EMPLOYER_FOLLOWUP_REPLY with the
       search_id stashed in temp_data so the router classifies their reply.
    4. Send the follow-up and mark search.followup_sent='asked'.
    5. Track EMPLOYER_FOLLOWUP_SENT analytics.

Usage: APP_ENV=production python -m scripts.send_followups
"""

import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
app_env = os.getenv("APP_ENV", "development")
env_file = f".env.{app_env}"
if Path(env_file).exists():
    load_dotenv(env_file)
elif Path(".env").exists():
    load_dotenv(".env")

from utils.logger import get_logger, log_info, log_error
from utils import analytics
from utils.analytics import track
from integrations.supabase_client import (
    init_supabase, get_searches_needing_followup, mark_search_followup,
    get_conversation, upsert_conversation, get_employer_report_count,
)
from integrations.whatsapp import init_whatsapp, send_message
from integrations.evolution_client import init_evolution, close_evolution
from integrations.meta_client import init_meta
from intelligence.skills_taxonomy import get_canonical_display_name
from bot.messages import EMPLOYER_FOLLOWUP_ASK, get_message

logger = get_logger("scripts.send_followups")


def _parse_temp_data(convo: dict | None) -> dict:
    if not convo:
        return {}
    raw = convo.get("temp_data")
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return {}
    if isinstance(raw, dict):
        return raw
    return {}


def _pick_language(temp_data: dict) -> str:
    lang = (temp_data.get("language") or "hinglish").lower()
    valid = ("hindi", "english", "hinglish", "punjabi", "marathi")
    return lang if lang in valid else "hinglish"


async def run() -> None:
    supabase_url = os.getenv("SUPABASE_URL", "")
    supabase_key = os.getenv("SUPABASE_SERVICE_KEY", "")
    whatsapp_mode = os.getenv("WHATSAPP_MODE", "evolution")

    if not supabase_url or not supabase_key:
        print("❌ SUPABASE_URL and SUPABASE_SERVICE_KEY must be set")
        return

    init_supabase(supabase_url, supabase_key)
    init_whatsapp(whatsapp_mode)

    if whatsapp_mode == "evolution":
        init_evolution(
            os.getenv("EVOLUTION_API_URL", ""),
            os.getenv("EVOLUTION_API_KEY", ""),
            os.getenv("EVOLUTION_INSTANCE", "naukrisaathi"),
        )
    else:
        init_meta(
            os.getenv("META_ACCESS_TOKEN", ""),
            os.getenv("META_PHONE_NUMBER_ID", ""),
            os.getenv("META_VERIFY_TOKEN", ""),
        )

    print(f"[ENV: {app_env}]")
    try:
        searches = await get_searches_needing_followup(min_hours=22, max_hours=48)
        if not searches:
            print("No searches need follow-up right now.")
            return

        print(f"Found {len(searches)} searches needing follow-up\n")

        sent = 0
        failed = 0

        for search in searches:
            search_id = search.get("id")
            employer_phone = search.get("employer_phone")
            canonical = search.get("canonical_skill") or ""
            skill_display = get_canonical_display_name(canonical) or "worker"

            if not employer_phone or not search_id:
                continue

            # Skip blocked employers (3+ distinct worker reports in 90 days).
            if await get_employer_report_count(employer_phone) >= 3:
                log_info(logger, "Skipping follow-up for blocked employer", phone=employer_phone)
                if not await mark_search_followup(search_id, "skipped"):
                    log_error(logger, "Failed to mark blocked followup skipped", search_id=search_id)
                continue

            # Pull conversation to respect language preference. Don't interrupt
            # mid-flow users — next hourly run picks them up within the 48h window.
            convo = await get_conversation(employer_phone)
            temp_data = _parse_temp_data(convo)
            current_state = (convo or {}).get("state", "IDLE")

            safe_to_move = current_state in (
                "IDLE", "EMPLOYER_COMPLETE", "EMPLOYER_SEARCH_AGAIN",
            )
            if not safe_to_move:
                log_info(logger, "Deferring follow-up for active conversation",
                         phone=employer_phone, state=current_state)
                continue

            lang = _pick_language(temp_data)
            message_text = get_message(EMPLOYER_FOLLOWUP_ASK, lang, skill=skill_display)

            try:
                ok = await send_message(employer_phone, message_text)
            except Exception as e:
                log_error(logger, "Follow-up send error", phone=employer_phone, error=str(e))
                ok = False

            if not ok:
                failed += 1
                print(f"  ❌ Send failed: {employer_phone} (search {search_id[:8]})")
                continue

            if not await mark_search_followup(search_id, "asked"):
                log_error(logger, "Failed to mark followup asked", search_id=search_id)

            if safe_to_move:
                # Stash the search_id so the reply handler can mark it positive/retry.
                temp_data["_followup_search_id"] = search_id
                await upsert_conversation(
                    employer_phone, "EMPLOYER_FOLLOWUP_REPLY", temp_data,
                    user_type="employer",
                )

            track(employer_phone, analytics.EMPLOYER_FOLLOWUP_SENT, {
                "search_id": search_id, "state_moved": safe_to_move,
            })
            sent += 1
            print(f"  ✅ Follow-up sent: {employer_phone} (search {search_id[:8]}) "
                  f"— {skill_display}")

            await asyncio.sleep(1)

        print(f"\n{'='*50}")
        print(f"  ✅ Sent: {sent}  |  ❌ Failed: {failed}  |  Total: {len(searches)}")
    finally:
        current = asyncio.current_task()
        pending = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        if whatsapp_mode == "evolution":
            await close_evolution()


if __name__ == "__main__":
    asyncio.run(run())
