"""
Admin Daily Digest — the bot messages YOU every morning with the numbers
that matter, so the platform runs without opening the dashboard.

Includes:
  - Pending worker approvals + pending ID verifications (action items)
  - Last 24h: new registrations, searches (total / zero-result), ratings
  - Safety: new employer reports, rate-limit + LLM-budget hits
  - Taxonomy: top unmatched search terms (last 7 days)

Also enforces message-log retention (deletes rows older than 90 days).

Cron (09:00 IST daily):
  0 9 * * * cd /home/sonix/NaukriSaathi/naukrisaathi && \
    APP_ENV=production /home/sonix/NaukriSaathi/.venv/bin/python -m scripts.admin_digest \
    >> /home/sonix/backup-logs/admin-digest.log 2>&1

Requires ADMIN_ALERT_PHONE in the env (same variable the watchdog uses).
"""

import asyncio
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone, timedelta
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
from utils.phone import normalise_phone
from integrations.supabase_client import (
    init_supabase, get_client, fetch_all_rows,
    get_pending_approval_count, get_pending_verification_count,
    get_reported_employers, prune_old_messages,
)
from integrations.whatsapp import init_whatsapp, send_message
from integrations.evolution_client import init_evolution, close_evolution
from integrations.meta_client import init_meta

logger = get_logger("scripts.admin_digest")


def _cutoff(hours: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


async def _count(table: str, hours: int = 24, **eq_filters) -> int:
    """Row count for a table within the window, with optional eq filters."""
    try:
        q = get_client().table(table).select("id", count="exact").gte(
            "created_at", _cutoff(hours))
        for col, val in eq_filters.items():
            q = q.eq(col, val)
        r = q.execute()
        return r.count or 0
    except Exception as e:
        log_error(logger, "Digest count failed", table=table, error=str(e))
        return 0


async def _event_count(event_type: str, hours: int = 24) -> int:
    try:
        r = get_client().table("events").select("id", count="exact").eq(
            "event_type", event_type).gte("created_at", _cutoff(hours)).execute()
        return r.count or 0
    except Exception as e:
        log_error(logger, "Digest event count failed", event=event_type, error=str(e))
        return 0


async def _top_unmatched_terms(days: int = 7, limit: int = 5) -> list[tuple[str, int]]:
    try:
        rows = fetch_all_rows(
            lambda: get_client().table("events").select("event_data").in_(
                "event_type", ["search_term_unresolved", "worker_skill_unresolved"]
            ).gte("created_at", _cutoff(days * 24))
        )
        c: Counter = Counter()
        for row in rows:
            data = row.get("event_data") or {}
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except Exception:
                    data = {}
            term = (data.get("term") or "").strip().lower()
            if term:
                c[term] += 1
        return c.most_common(limit)
    except Exception as e:
        log_error(logger, "Digest unmatched terms failed", error=str(e))
        return []


async def run() -> None:
    supabase_url = os.getenv("SUPABASE_URL", "")
    supabase_key = os.getenv("SUPABASE_SERVICE_KEY", "")
    whatsapp_mode = os.getenv("WHATSAPP_MODE", "evolution")
    admin = normalise_phone(os.getenv("ADMIN_ALERT_PHONE", "").strip() or "")

    if not supabase_url or not supabase_key:
        print("SUPABASE_URL and SUPABASE_SERVICE_KEY must be set")
        return
    if not admin:
        print("ADMIN_ALERT_PHONE not set — nothing to send to")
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
        # ── Gather ────────────────────────────────────────────────
        pending_approvals = await get_pending_approval_count()
        pending_verifications = await get_pending_verification_count()

        new_workers = await _count("workers", 24)
        searches_total = await _count("searches", 24)
        zero_results = await _event_count("employer_no_workers_found", 24)
        new_ratings = await _count("ratings", 24)
        new_reports = await _count("employer_reports", 24)
        rate_limited = await _event_count("rate_limited", 24)
        budget_hits = await _event_count("llm_budget_exceeded", 24)
        unmatched = await _top_unmatched_terms()
        reported = [r for r in await get_reported_employers(days=30) if r["blocked"]]

        # ── Compose ───────────────────────────────────────────────
        lines = ["NaukriSaathi — Daily Digest", ""]

        action = []
        if pending_approvals:
            action.append(f"- {pending_approvals} worker(s) awaiting APPROVAL")
        if pending_verifications:
            action.append(f"- {pending_verifications} ID verification(s) to review")
        if action:
            lines.append("Needs you:")
            lines.extend(action)
            lines.append("")

        lines.append("Last 24h:")
        lines.append(f"- New workers: {new_workers}")
        lines.append(f"- Searches: {searches_total} ({zero_results} found nothing)")
        if new_ratings:
            lines.append(f"- Ratings: {new_ratings}")
        if new_reports:
            lines.append(f"- Employer reports: {new_reports}")
        if rate_limited or budget_hits:
            lines.append(f"- Abuse: {rate_limited} rate-limited, {budget_hits} LLM-budget hits")

        if unmatched:
            lines.append("")
            lines.append("Top unmatched terms (7d):")
            for term, count in unmatched:
                lines.append(f"- \"{term}\" x{count}")

        if reported:
            lines.append("")
            lines.append(f"Blocked employers: {len(reported)} (see /admin/analytics)")

        text = "\n".join(lines)

        ok = await send_message(admin, text)
        print(f"[ENV: {app_env}] digest sent: {ok}")
        log_info(logger, "Admin digest sent", ok=ok)

        # ── Retention: prune message log older than 90 days ───────
        await prune_old_messages(days=90)
    finally:
        # Drain fire-and-forget log_message_bg tasks and close pooled HTTP client.
        current = asyncio.current_task()
        pending = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        if whatsapp_mode == "evolution":
            await close_evolution()


if __name__ == "__main__":
    asyncio.run(run())
