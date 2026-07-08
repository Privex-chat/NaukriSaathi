"""
Ping inactive workers — sends WhatsApp reminders to workers
who haven't updated in 14+ days.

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

from utils.logger import get_logger, log_info
from integrations.supabase_client import init_supabase, get_workers_needing_ping
from integrations.whatsapp import init_whatsapp, send_message
from integrations.evolution_client import init_evolution
from integrations.meta_client import init_meta

logger = get_logger("scripts.ping_workers")

PING_MESSAGE_TEMPLATE = (
    "Namaste {name} 👋\n"
    "Aap NaukriSaathi mein registered hain.\n"
    "Agar aap abhi bhi kaam ke liye available hain, to ACTIVE bhejein.\n"
    "Agar nahi, to PAUSE bhejein.\n\n"
    "(If no reply in 3 days, your listing will be paused automatically)"
)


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

    print(f"[ENV: {app_env}]")
    workers = await get_workers_needing_ping(days=14)
    print(f"Found {len(workers)} workers needing ping\n")

    if not workers:
        print("No workers to ping. All good!")
        return

    sent = 0
    failed = 0

    for w in workers:
        name = w.get("name", "Worker")
        phone = w.get("phone", "")
        if not phone:
            continue

        message = PING_MESSAGE_TEMPLATE.format(name=name)
        try:
            success = await send_message(phone, message)
            if success:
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
    print(f"  ✅ Sent: {sent}  |  ❌ Failed: {failed}  |  Total: {len(workers)}")


if __name__ == "__main__":
    asyncio.run(ping())
