"""
Structured JSON logging for NaukriSaathi.
All log statements across the codebase use this module.
Respects LOG_LEVEL env var (DEBUG, INFO, WARNING, ERROR).
"""

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone


LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

_PHONE_KEYS = {"phone", "employer_phone", "worker_phone", "reported_phone"}
_MAYBE_PHONE_KEYS = {"employer", "worker", "raw", "target"}
_PHONE_DIGITS_RE = re.compile(r"^\+?\d{10,15}$")
_PN_JID_RE = re.compile(r"^(\d{10,15})(?::\d+)?(@s\.whatsapp\.net)$")


def _mask_digits(val: str) -> str:
    digits = re.sub(r"\D", "", val)
    if len(digits) < 4:
        return "****"
    return "****" + digits[-4:]


def _mask_log_data(data: dict) -> dict:
    """Mask phone numbers in structured log fields (DPDP / docs policy)."""
    masked: dict = {}
    for k, v in data.items():
        if isinstance(v, str) and v and "*" not in v:
            if k in _PHONE_KEYS:
                pn_match = _PN_JID_RE.match(v)
                masked[k] = f"****{pn_match.group(1)[-4:]}{pn_match.group(2)}" if pn_match else _mask_digits(v)
                continue
            if k in _MAYBE_PHONE_KEYS:
                pn_match = _PN_JID_RE.match(v)
                if pn_match:
                    masked[k] = f"****{pn_match.group(1)[-4:]}{pn_match.group(2)}"
                    continue
                if _PHONE_DIGITS_RE.match(v):
                    masked[k] = _mask_digits(v)
                    continue
        masked[k] = v
    return masked


def set_log_level(level_name: str) -> None:
    """Update global LOG_LEVEL and all existing NaukriSaathi loggers at runtime."""
    global LOG_LEVEL
    resolved = getattr(logging, (level_name or "INFO").upper().strip(), logging.INFO)
    LOG_LEVEL = logging.getLevelName(resolved)
    for name, obj in list(logging.Logger.manager.loggerDict.items()):
        if isinstance(obj, logging.Logger) and obj.handlers:
            obj.setLevel(resolved)


class JSONFormatter(logging.Formatter):
    """Formats log records as JSON lines for structured logging."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if hasattr(record, "extra_data") and record.extra_data:
            log_entry["data"] = record.extra_data
        if record.exc_info and record.exc_info[1]:
            log_entry["exception"] = {
                "type": type(record.exc_info[1]).__name__,
                "message": str(record.exc_info[1]),
            }
        return json.dumps(log_entry, ensure_ascii=False, default=str)


def get_logger(name: str) -> logging.Logger:
    """Get a structured JSON logger by name."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JSONFormatter())
        logger.addHandler(handler)
        level = getattr(logging, LOG_LEVEL, logging.INFO)
        logger.setLevel(level)
        logger.propagate = False
    return logger


def log_with_data(logger: logging.Logger, level: int, message: str, **kwargs):
    """Log a message with extra structured data."""
    record = logger.makeRecord(
        name=logger.name,
        level=level,
        fn="",
        lno=0,
        msg=message,
        args=(),
        exc_info=None,
    )
    record.extra_data = _mask_log_data(kwargs)  # type: ignore[attr-defined]
    logger.handle(record)


def log_info(logger: logging.Logger, message: str, **kwargs):
    log_with_data(logger, logging.INFO, message, **kwargs)


def log_error(logger: logging.Logger, message: str, **kwargs):
    log_with_data(logger, logging.ERROR, message, **kwargs)


def log_warning(logger: logging.Logger, message: str, **kwargs):
    log_with_data(logger, logging.WARNING, message, **kwargs)


def log_debug(logger: logging.Logger, message: str, **kwargs):
    log_with_data(logger, logging.DEBUG, message, **kwargs)
