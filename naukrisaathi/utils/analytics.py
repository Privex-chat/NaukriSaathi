"""
Analytics event tracking — logs user actions for funnel analysis.
All events are written to the 'events' table in Supabase.
Fire-and-forget: never blocks the main flow if tracking fails.
"""

import asyncio
from datetime import datetime, timezone
from utils.logger import get_logger, log_error

logger = get_logger("utils.analytics")

# Lazy reference to avoid circular imports
_supabase_client = None


def _get_client():
    global _supabase_client
    if _supabase_client is None:
        from integrations.supabase_client import get_client
        _supabase_client = get_client()
    return _supabase_client


async def _write_event(phone: str, event_type: str, data: dict | None = None):
    """Write event to Supabase. Silently fails — never blocks the bot."""
    try:
        _get_client().table("events").insert({
            "phone": phone,
            "event_type": event_type,
            "event_data": data or {},
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
    except Exception as e:
        log_error(logger, "Failed to write analytics event",
                  event_type=event_type, error=str(e))


def track(phone: str, event_type: str, data: dict | None = None):
    """
    Fire-and-forget event tracking. Call this from anywhere.
    Never awaited in the main flow — runs in background.

    Usage:
        track(phone, "worker_registration_completed", {"skill": "plumber", "city": "Chandigarh"})
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(_write_event(phone, event_type, data))
        else:
            loop.run_until_complete(_write_event(phone, event_type, data))
    except RuntimeError:
        # No event loop — skip tracking silently
        pass


# ─── Event type constants ──────────────────────────────────

# User lifecycle
FIRST_MESSAGE = "first_message"
LANGUAGE_SELECTED = "language_selected"
INTENT_SELECTED = "intent_selected"
RETURNING_USER = "returning_user"
RESET_TRIGGERED = "reset_triggered"

# Worker funnel
WORKER_REG_STARTED = "worker_registration_started"
WORKER_REG_COMPLETED = "worker_registration_completed"
WORKER_REG_ABANDONED = "worker_registration_abandoned"
WORKER_PROFILE_PAUSED = "worker_profile_paused"
WORKER_PROFILE_RESUMED = "worker_profile_resumed"
WORKER_PROFILE_DELETED = "worker_profile_deleted"
WORKER_PROFILE_UPDATED = "worker_profile_updated"

# Employer funnel
EMPLOYER_SEARCH_STARTED = "employer_search_started"
EMPLOYER_SEARCH_CONFIRMED = "employer_search_confirmed"
EMPLOYER_PAYMENT_LINK_SENT = "employer_payment_link_sent"
EMPLOYER_PAYMENT_COMPLETED = "employer_payment_completed"
EMPLOYER_RESULTS_SENT = "employer_results_sent"
EMPLOYER_NO_WORKERS_FOUND = "employer_no_workers_found"
EMPLOYER_RESULTS_REPLAYED = "employer_results_replayed"
EMPLOYER_NOTIFY_REQUESTED = "employer_notify_requested"
EMPLOYER_FOLLOWUP_SENT = "employer_followup_sent"
EMPLOYER_FOLLOWUP_POSITIVE = "employer_followup_positive"
EMPLOYER_FOLLOWUP_RETRY = "employer_followup_retry"
EMPLOYER_RATING_SUBMITTED = "employer_rating_submitted"

# Worker lifecycle (extended)
RETURNING_WORKER_KEPT_PROFILE = "returning_worker_kept_profile"
WORKER_LEAD_NOTIFICATION_SENT = "worker_lead_notification_sent"

# Taxonomy growth signals
SEARCH_TERM_UNRESOLVED = "search_term_unresolved"
WORKER_SKILL_UNRESOLVED = "worker_skill_unresolved"

# Safety
WORKER_REPORT_SUBMITTED = "worker_report_submitted"
EMPLOYER_BLOCKED_ATTEMPT = "employer_blocked_attempt"

# System
ERROR_OCCURRED = "error_occurred"
VOICE_NOTE_RECEIVED = "voice_note_received"
RATE_LIMITED = "rate_limited"
LLM_BUDGET_EXCEEDED = "llm_budget_exceeded"
