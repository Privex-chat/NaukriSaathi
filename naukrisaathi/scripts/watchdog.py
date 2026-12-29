"""
Watchdog — health-checks the backend + WhatsApp link and alerts the admin's
own WhatsApp number when something is wrong. Built for a home-server deploy
where a power cut, a docker restart, or an Evolution QR de-link can cause a
silent multi-day outage.

Checks:
  1. Backend health   — GET {WATCHDOG_HEALTH_URL} returns 200 + status "ok".
  2. WhatsApp link     — Evolution instance connection state is "open".

Run from cron every few minutes:
  */5 * * * * cd /home/sonix/NaukriSaathi/naukrisaathi && \
    APP_ENV=production /home/sonix/NaukriSaathi/.venv/bin/python -m scripts.watchdog \
    >> /home/sonix/backup-logs/watchdog.log 2>&1

Alerts are debounced via a small state file: you get ONE message when a
problem starts, ONE when it recovers, and a reminder every
WATCHDOG_REALERT_HOURS if it persists — never a message every 5 minutes.

Caveat: alerts are delivered through the same Evolution instance being
monitored, so a full WhatsApp de-link can't self-notify over WhatsApp. The
console / cron log always records the failure regardless, and a backend
crash (Evolution still up) does alert normally.

Env:
  ADMIN_ALERT_PHONE      — your own number, e.g. 919812345678 (required to alert)
  WATCHDOG_HEALTH_URL    — default http://127.0.0.1:8000/
  WATCHDOG_REALERT_HOURS — default 3
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
app_env = os.getenv("APP_ENV", "development")
env_file = f".env.{app_env}"
if Path(env_file).exists():
    load_dotenv(env_file)
elif Path(".env").exists():
    load_dotenv(".env")

import httpx
from utils.logger import get_logger, log_info, log_error
from utils.phone import normalise_phone

logger = get_logger("scripts.watchdog")

STATE_FILE = Path(os.path.expanduser("~/.naukrisaathi-watchdog.json"))
HEALTH_URL = os.getenv("WATCHDOG_HEALTH_URL", "http://127.0.0.1:8000/")
REALERT_HOURS = float(os.getenv("WATCHDOG_REALERT_HOURS", "3"))
WHATSAPP_MODE = os.getenv("WHATSAPP_MODE", "evolution").lower().strip()


async def _check_backend() -> str | None:
    """Return a problem description if the backend is unhealthy, else None."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(HEALTH_URL)
        if r.status_code != 200:
            return f"Backend returned HTTP {r.status_code}"
        try:
            data = r.json()
        except Exception:
            return "Backend returned non-JSON body"
        if data.get("status") != "ok":
            return f"Backend status = {data.get('status')!r}"
        return None
    except Exception as e:
        return f"Backend unreachable at {HEALTH_URL} ({e})"


async def _check_whatsapp() -> str | None:
    """Return a problem description if the WhatsApp link is down, else None."""
    if WHATSAPP_MODE != "evolution":
        # Meta Cloud API has no equivalent 'connection state'; nothing to poll.
        return None
    try:
        from integrations.evolution_client import init_evolution, get_connection_state
        init_evolution(
            os.getenv("EVOLUTION_API_URL", ""),
            os.getenv("EVOLUTION_API_KEY", ""),
            os.getenv("EVOLUTION_INSTANCE", "naukrisaathi"),
        )
        state = await get_connection_state()
        if state is None:
            return "Evolution API unreachable (WhatsApp gateway down?)"
        if state == "license_required":
            return "Evolution API v2.4.0 needs license activation (HTTP 503 LICENSE_REQUIRED)"
        if state != "open":
            return f"WhatsApp instance state = {state!r} (needs re-link / QR scan)"
        return None
    except Exception as e:
        return f"WhatsApp check failed: {e}"


async def _alert(text: str) -> bool:
    """Send an alert to the admin's own WhatsApp number. Best-effort."""
    admin_raw = os.getenv("ADMIN_ALERT_PHONE", "").strip()
    if not admin_raw:
        log_error(logger, "ADMIN_ALERT_PHONE not set — cannot send WhatsApp alert")
        return False
    admin = normalise_phone(admin_raw)
    if not admin:
        log_error(logger, "ADMIN_ALERT_PHONE is not a valid number", raw=admin_raw)
        return False
    try:
        from integrations.whatsapp import init_whatsapp, send_message
        init_whatsapp(WHATSAPP_MODE)
        if WHATSAPP_MODE == "evolution":
            from integrations.evolution_client import init_evolution
            init_evolution(
                os.getenv("EVOLUTION_API_URL", ""),
                os.getenv("EVOLUTION_API_KEY", ""),
                os.getenv("EVOLUTION_INSTANCE", "naukrisaathi"),
            )
        else:
            from integrations.meta_client import init_meta
            init_meta(
                os.getenv("META_ACCESS_TOKEN", ""),
                os.getenv("META_PHONE_NUMBER_ID", ""),
                os.getenv("META_VERIFY_TOKEN", ""),
            )
        ok = await send_message(admin, text)
        return bool(ok)
    except Exception as e:
        log_error(logger, "Failed to send watchdog alert", error=str(e))
        return False


def _load_state() -> dict:
    try:
        if STATE_FILE.exists():
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_state(d: dict) -> None:
    try:
        STATE_FILE.write_text(json.dumps(d), encoding="utf-8")
    except Exception as e:
        log_error(logger, "Failed to persist watchdog state", error=str(e))


async def run() -> None:
    try:
        problems = []
        for check in (_check_backend(), _check_whatsapp()):
            problem = await check
            if problem:
                problems.append(problem)

        now = time.time()
        state = _load_state()
        prev_bad = bool(state.get("bad"))
        last_alert = float(state.get("last_alert_ts", 0) or 0)

        if problems:
            body = "NaukriSaathi ALERT\n\n" + "\n".join(f"- {p}" for p in problems)
            is_new = not prev_bad
            cooldown_passed = (now - last_alert) > REALERT_HOURS * 3600
            if is_new or cooldown_passed:
                sent = await _alert(body)
                # Only advance cooldown timestamp when delivery succeeded so failures retry.
                _save_state({
                    "bad": True,
                    "last_alert_ts": now if sent else 0.0,
                    "problems": problems,
                })
                log_info(logger, "Watchdog problems detected", problems=problems,
                         alert_sent=sent)
            else:
                # Still bad, within cooldown — update record, don't re-message.
                state.update({"bad": True, "problems": problems})
                _save_state(state)
            print(f"[WATCHDOG] PROBLEM: {'; '.join(problems)}")
            sys.exit(1)

        # All healthy.
        if prev_bad:
            await _alert("NaukriSaathi recovered — all systems back to normal.")
            log_info(logger, "Watchdog: recovered")
        _save_state({"bad": False, "last_alert_ts": now})
        print("[WATCHDOG] OK")
    finally:
        if WHATSAPP_MODE == "evolution":
            from integrations.evolution_client import close_evolution
            await close_evolution()


if __name__ == "__main__":
    asyncio.run(run())
