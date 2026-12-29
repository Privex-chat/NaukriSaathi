"""
Phone number normalisation for Indian numbers.
All numbers stored as 91XXXXXXXXXX (12 digits, no +).
"""

import re
from utils.logger import get_logger, log_warning

logger = get_logger("utils.phone")


def normalise_phone(raw: str) -> str | None:
    """
    Normalise an Indian phone number to 91XXXXXXXXXX format.

    Handles formats:
      +91XXXXXXXXXX, 91XXXXXXXXXX, 0XXXXXXXXXX, XXXXXXXXXX,
      919876543210@s.whatsapp.net, etc.

    Returns None if the number cannot be normalised to a valid 10-digit Indian number.
    """
    if not raw:
        return None

    # Strip WhatsApp JID suffix and any :device suffix
    cleaned = raw.split("@", 1)[0].split(":", 1)[0]

    # Remove all non-digit characters
    cleaned = re.sub(r"\D", "", cleaned)

    if not cleaned:
        return None

    # Handle various formats
    if len(cleaned) == 12 and cleaned.startswith("91"):
        # Already 91XXXXXXXXXX
        digits = cleaned
    elif len(cleaned) == 11 and cleaned.startswith("0"):
        # 0XXXXXXXXXX → 91XXXXXXXXXX
        digits = "91" + cleaned[1:]
    elif len(cleaned) == 10:
        # XXXXXXXXXX → 91XXXXXXXXXX
        digits = "91" + cleaned
    elif len(cleaned) == 13 and cleaned.startswith("091"):
        # 091XXXXXXXXXX
        digits = "91" + cleaned[3:]
    else:
        log_warning(logger, "Cannot normalise phone number", raw=raw, cleaned=cleaned)
        return None

    # Validate: must be 12 digits starting with 91, mobile number starts with 6-9
    if len(digits) != 12 or not digits.startswith("91"):
        return None
    mobile_part = digits[2:]
    if mobile_part[0] not in "6789":
        log_warning(logger, "Invalid Indian mobile number", raw=raw, digits=digits)
        return None

    return digits


def phone_from_jid(jid: str) -> str | None:
    """Extract and normalise phone from WhatsApp JID like 919876543210@s.whatsapp.net."""
    return normalise_phone(jid)


def mask_phone(phone: str) -> str:
    """Mask phone for display: show only last 4 digits. E.g. '91XXXXXXXX1234' → '****1234'."""
    if not phone or len(phone) < 4:
        return "****"
    return "****" + phone[-4:]
