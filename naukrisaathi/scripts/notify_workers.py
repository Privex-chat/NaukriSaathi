"""
Worker Lead Daily Digest — sends each worker a WhatsApp summary of
how many employers picked up their number in the last 24 hours.

Invoked by cron once a day (e.g. 10:00 IST). Steps:

    1. Pull all worker_leads with status='delivered' from last 24h.
    2. Group by worker_phone — each worker gets one message regardless
       of how many leads they received.
    3. Compose and send the digest (single vs. multi template).
    4. On success, mark those leads as 'notified'; on failure mark 'failed'.
    5. Track analytics event per message sent.

Usage: APP_ENV=production python -m scripts.notify_workers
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
from utils import analytics
from utils.analytics import track
from integrations.supabase_client import (
    init_supabase, get_pending_worker_leads,
    mark_leads_notified, mark_leads_skipped, mark_leads_failed, get_worker_by_phone,
    get_user_language,
)
from integrations.whatsapp import init_whatsapp, send_message
from integrations.evolution_client import init_evolution, close_evolution
from integrations.meta_client import init_meta
from intelligence.skills_taxonomy import get_canonical_display_name
from bot.messages import (
    WORKER_LEAD_DIGEST_SINGLE, WORKER_LEAD_DIGEST_MULTI, get_message,
)

logger = get_logger("scripts.notify_workers")


def _group_leads_by_worker(leads: list[dict]) -> dict[str, list[dict]]:
    """Group a flat list of lead rows by worker_phone."""
    grouped: dict[str, list[dict]] = {}
    for lead in leads:
        phone = lead.get("worker_phone")
        if not phone:
            continue
        grouped.setdefault(phone, []).append(lead)
    return grouped


def _compose_digest(worker: dict | None, leads: list[dict],
                     lang: str = "hinglish") -> tuple[str, str]:
    """
    Return (message_text, language) for a worker's digest in the worker's
    chosen UI language. Uses the single-lead template if count == 1, else
    the multi template. Area list is deduped and truncated to 3.
    """
    name = (worker or {}).get("name") or "ji"
    count = len(leads)

    # Primary skill: first lead's skill (they're typically all the same
    # since leads are created per search, but multi-skill workers can
    # receive different categories — show the most common).
    skill_counts: dict[str, int] = {}
    for lead in leads:
        s = lead.get("skill") or ""
        if s:
            skill_counts[s] = skill_counts.get(s, 0) + 1
    top_skill_key = max(skill_counts, key=skill_counts.get) if skill_counts else ""
    skill_display = get_canonical_display_name(top_skill_key) if top_skill_key else "kaam"

    # Area list: dedupe, cap at 3
    seen: set = set()
    areas = []
    for lead in leads:
        a = (lead.get("area") or "").strip()
        c = (lead.get("city") or "").strip()
        label = a or c
        if not label or label in seen:
            continue
        seen.add(label)
        areas.append(label)
        if len(areas) >= 3:
            break
    areas_display = ", ".join(areas) if areas else "aapke area"

    if count == 1:
        text = get_message(
            WORKER_LEAD_DIGEST_SINGLE, lang,
            name=name, skill=skill_display, area=areas_display,
        )
    else:
        text = get_message(
            WORKER_LEAD_DIGEST_MULTI, lang,
            name=name, count=count, skill=skill_display, areas=areas_display,
        )
    return text, lang


async def send_digests() -> None:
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
        leads = await get_pending_worker_leads(hours=168)
        if not leads:
            print("No pending worker leads. Nothing to do.")
            return

        grouped = _group_leads_by_worker(leads)
        print(f"Found {len(leads)} pending leads across {len(grouped)} workers\n")

        sent_count = 0
        failed_count = 0

        for worker_phone, worker_leads_list in grouped.items():
            lead_ids = [l["id"] for l in worker_leads_list if l.get("id")]

            # Look up worker to personalize + pick language.
            worker = await get_worker_by_phone(worker_phone)
            if not worker or worker.get("name") == "[DELETED]":
                log_error(logger, "Worker not found for digest", phone=worker_phone)
                if not await mark_leads_failed(lead_ids):
                    log_error(logger, "Failed to mark leads failed", phone=worker_phone)
                failed_count += 1
                continue

            if not worker.get("is_active", True) or worker.get("approval_status") != "approved":
                # Explicitly paused or unapproved workers should not receive lead digests.
                log_info(logger, "Skipping inactive/unapproved worker", phone=worker_phone)
                if not await mark_leads_skipped(lead_ids):
                    log_error(logger, "Failed to mark leads skipped", phone=worker_phone)
                continue

            worker_lang = await get_user_language(worker_phone)
            message_text, lang = _compose_digest(worker, worker_leads_list,
                                                 lang=worker_lang)

            try:
                ok = await send_message(worker_phone, message_text)
                if ok:
                    if not await mark_leads_notified(lead_ids):
                        log_error(logger, "Failed to mark leads notified", phone=worker_phone)
                    sent_count += 1
                    track(worker_phone, analytics.WORKER_LEAD_NOTIFICATION_SENT, {
                        "lead_count": len(worker_leads_list),
                        "language": lang,
                    })
                    print(f"  ✅ Digest sent: {worker.get('name', 'Worker')} "
                          f"({worker_phone}) — {len(worker_leads_list)} lead(s)")
                else:
                    if not await mark_leads_failed(lead_ids):
                        log_error(logger, "Failed to mark leads failed", phone=worker_phone)
                    failed_count += 1
                    print(f"  ❌ Send failed: {worker_phone}")
            except Exception as e:
                log_error(logger, "Digest send error", phone=worker_phone, error=str(e))
                if not await mark_leads_failed(lead_ids):
                    log_error(logger, "Failed to mark leads failed", phone=worker_phone)
                failed_count += 1
                print(f"  ❌ Error: {worker_phone}: {e}")

            # Gentle throttle — don't flood WhatsApp gateway.
            await asyncio.sleep(1)

        print(f"\n{'='*50}")
        print(f"  ✅ Sent: {sent_count}  |  ❌ Failed: {failed_count}  |  "
              f"Workers: {len(grouped)}  |  Leads: {len(leads)}")
    finally:
        current = asyncio.current_task()
        pending = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        if whatsapp_mode == "evolution":
            await close_evolution()


if __name__ == "__main__":
    asyncio.run(send_digests())
