"""
Ping inactive workers — sends WhatsApp reminders to approved workers
who haven't updated in 14+ days, and auto-pauses workers who were pinged
3+ days ago without replying/resuming.

Usage: APP_ENV=development python -m scripts.ping_workers
"""

import asyncio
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
from integrations.supabase_client import (
    init_supabase, get_workers_needing_ping, get_workers_to_autopause,
    mark_worker_pinged, set_worker_active, clear_worker_ping, get_user_language,
)
from integrations.whatsapp import init_whatsapp, send_message
from integrations.evolution_client import init_evolution, close_evolution
from integrations.meta_client import init_meta
from bot.messages import get_message, PING_MESSAGE, AUTOPAUSE_MESSAGE

logger = get_logger("scripts.ping_workers")


async def _flush_bg_tasks() -> None:
    current = asyncio.current_task()
    pending = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)


async def ping():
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

    try:
        print(f"[ENV: {app_env}]")

        # ── Step 1: Auto-pause workers pinged 3+ days ago with no reply ──
        stale = await get_workers_to_autopause(grace_days=3)
        paused = 0
        for w in stale:
            phone = w.get("phone", "")
            name = w.get("name", "Worker")
            if not phone:
                continue
            ok = await set_worker_active(phone, False)
            if ok:
                await clear_worker_ping(phone)
                paused += 1
                lang = await get_user_language(phone)
                try:
                    await send_message(phone, get_message(AUTOPAUSE_MESSAGE, lang, name=name))
                except Exception as e:
                    log_error(logger, "Failed to send auto-pause notice", phone=phone, error=str(e))
                print(f"  ⏸ Auto-paused: {name} ({phone})")
                await asyncio.sleep(1)

        # ── Step 2: Ping inactive workers not yet pinged ──
        workers = await get_workers_needing_ping(days=14)
        print(f"Found {len(workers)} workers needing ping ({paused} auto-paused)\n")

        sent = 0
        failed = 0

        for w in workers:
            name = w.get("name", "Worker")
            phone = w.get("phone", "")
            if not phone:
                continue

            lang = await get_user_language(phone)
            message = get_message(PING_MESSAGE, lang, name=name)
            try:
                success = await send_message(phone, message)
                if success:
                    await mark_worker_pinged(phone)
                    log_info(logger, "Inactivity ping sent", phone=phone, lang=lang)
                    print(f"  ✅ Pinged: {name} ({phone})")
                    sent += 1
                else:
                    print(f"  ❌ Failed: {name} ({phone})")
                    failed += 1
            except Exception as e:
                print(f"  ❌ Error: {name} ({phone}): {e}")
                failed += 1

            await asyncio.sleep(1)

        print(f"\n{'='*50}")
        print(f"  ⏸ Auto-paused: {paused}  |  ✅ Pinged: {sent}  |  ❌ Failed: {failed}  |  Total: {len(workers)}")
    finally:
        await _flush_bg_tasks()
        if whatsapp_mode == "evolution":
            await close_evolution()


if __name__ == "__main__":
    asyncio.run(ping())
