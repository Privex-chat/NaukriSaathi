"""
Request guard — message deduplication, per-phone async locking, and rate limiting.
Prevents double-processing, race conditions, and spam.
"""

import asyncio
import contextvars
import time
from collections import OrderedDict
from utils.logger import get_logger, log_info, log_warning

logger = get_logger("utils.request_guard")

# ─── Message Deduplication ──────────────────────────────────
# In-memory LRU cache of processed message IDs with TTL.
# WhatsApp sends the same webhook 2-3x; this catches duplicates.

_seen_messages: OrderedDict[str, float] = OrderedDict()
_DEDUP_TTL_SECONDS = 300  # 5 minutes
_DEDUP_MAX_SIZE = 5000


def is_duplicate_message(message_id: str) -> bool:
    """
    Check if a message ID has already been processed.
    Returns True if duplicate (should be skipped).
    """
    if not message_id:
        return False  # No ID = can't deduplicate, process it

    now = time.time()

    # Evict expired entries
    while _seen_messages:
        oldest_key, oldest_time = next(iter(_seen_messages.items()))
        if now - oldest_time > _DEDUP_TTL_SECONDS:
            _seen_messages.pop(oldest_key)
        else:
            break

    # Evict if over max size
    while len(_seen_messages) >= _DEDUP_MAX_SIZE:
        _seen_messages.popitem(last=False)

    if message_id in _seen_messages:
        log_info(logger, "Duplicate message ignored", message_id=message_id)
        return True

    _seen_messages[message_id] = now
    return False


# ─── Per-Phone Async Lock ───────────────────────────────────
# Ensures only one message per phone number is processed at a time.
# Prevents state machine corruption from concurrent messages.

_phone_locks: dict[str, asyncio.Lock] = {}
_LOCK_MAX_SIZE = 2000


def get_phone_lock(phone: str) -> asyncio.Lock:
    """Get or create an async lock for a phone number."""
    # Evict old locks if too many accumulate (unlikely but safe)
    if len(_phone_locks) >= _LOCK_MAX_SIZE:
        # Remove first 500 entries (they're likely idle)
        keys_to_remove = list(_phone_locks.keys())[:500]
        for k in keys_to_remove:
            lock = _phone_locks.get(k)
            if lock and not lock.locked():
                _phone_locks.pop(k, None)

    if phone not in _phone_locks:
        _phone_locks[phone] = asyncio.Lock()
    return _phone_locks[phone]


# ─── Simple Rate Limiter ────────────────────────────────────
# Prevents a single user from spamming (max N messages per minute).

_rate_tracker: dict[str, list[float]] = {}
_RATE_LIMIT_WINDOW = 60  # seconds
_RATE_LIMIT_MAX = 15  # max messages per window


def is_rate_limited(phone: str) -> bool:
    """
    Check if a phone number has exceeded the rate limit.
    Returns True if rate-limited (should be throttled).
    """
    now = time.time()

    if phone not in _rate_tracker:
        _rate_tracker[phone] = []

    # Remove timestamps outside the window
    _rate_tracker[phone] = [
        t for t in _rate_tracker[phone]
        if now - t < _RATE_LIMIT_WINDOW
    ]

    if len(_rate_tracker[phone]) >= _RATE_LIMIT_MAX:
        log_warning(logger, "Rate limited", phone=phone,
                    count=len(_rate_tracker[phone]))
        return True

    _rate_tracker[phone].append(now)
    return False


# ─── Daily LLM Budget (per phone) ───────────────────────────
# The 60-second rate limit caps *messages*, not *cost*. A patient abuser
# can trickle one message every few seconds all day and still burn Groq /
# Claude quota. This counts LLM-bearing turns per phone per calendar day
# (UTC) and cuts them off past a generous ceiling — real users never hit
# it (a full registration or search is 2-4 LLM calls), a scripted abuser
# does. In-memory, same trade-off as everything else here: resets on
# restart and is per-process (pin PM2 to instances:1).

_llm_budget: dict[str, tuple[str, int]] = {}   # phone -> (utc_date, count)
_LLM_DAILY_MAX = 40
_BUDGET_MAX_SIZE = 5000


def _utc_day() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def is_llm_budget_exceeded(phone: str) -> bool:
    """
    True if this phone has already used its daily LLM allowance — checked
    WITHOUT consuming budget, so callers can decide before spending a call.
    """
    day = _utc_day()
    used_day, count = _llm_budget.get(phone, (day, 0))
    if used_day != day:
        return False  # new day, fresh budget
    return count >= _LLM_DAILY_MAX


def consume_llm_budget(phone: str) -> bool:
    """
    Record one LLM-bearing turn for this phone. Returns True if the turn is
    allowed (budget remaining), False if the daily ceiling is now hit.
    Call this once per inbound turn that will trigger LLM extraction.
    """
    day = _utc_day()
    used_day, count = _llm_budget.get(phone, (day, 0))
    if used_day != day:
        count = 0  # roll over to the new day

    if count >= _LLM_DAILY_MAX:
        log_warning(logger, "Daily LLM budget exceeded", phone=phone, count=count)
        _llm_budget[phone] = (day, count)  # keep the date current
        return False

    # Evict stale previous-day entries first so active abusers can't reset today's count.
    if len(_llm_budget) >= _BUDGET_MAX_SIZE and phone not in _llm_budget:
        stale_keys = [k for k, (d, _) in _llm_budget.items() if d != day]
        for k in stale_keys[:500]:
            _llm_budget.pop(k, None)
        if len(_llm_budget) >= _BUDGET_MAX_SIZE:
            for k in list(_llm_budget.keys())[:500]:
                _llm_budget.pop(k, None)

    _llm_budget[phone] = (day, count + 1)
    return True


# Active inbound phone for charging LLM budget strictly when an LLM call executes.
_current_llm_phone: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "current_llm_phone", default=None,
)


class LLMBudgetExceededError(Exception):
    """Raised when the current inbound phone has exhausted its daily LLM budget."""


def set_current_llm_phone(phone: str | None) -> contextvars.Token:
    return _current_llm_phone.set(phone)


def reset_current_llm_phone(token: contextvars.Token) -> None:
    _current_llm_phone.reset(token)


def charge_current_llm_budget() -> None:
    """Charge 1 unit of daily LLM budget to the active request phone, if any."""
    phone = _current_llm_phone.get()
    if phone and not consume_llm_budget(phone):
        raise LLMBudgetExceededError(phone)
