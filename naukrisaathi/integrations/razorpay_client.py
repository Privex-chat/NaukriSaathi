"""
Razorpay client — payment link creation and webhook verification.
"""

import asyncio
import hashlib
import hmac
import razorpay
from utils.logger import get_logger, log_info, log_error

logger = get_logger("integrations.razorpay")

_client: razorpay.Client | None = None
_key_secret: str = ""
_webhook_secret: str = ""
_app_base_url: str = ""


def init_razorpay(key_id: str, key_secret: str, webhook_secret: str, app_base_url: str):
    """Initialise Razorpay client."""
    global _client, _key_secret, _webhook_secret, _app_base_url
    _client = razorpay.Client(auth=(key_id, key_secret))
    _key_secret = key_secret
    _webhook_secret = webhook_secret
    _app_base_url = app_base_url.rstrip("/")
    log_info(logger, "Razorpay client initialised")


def get_client() -> razorpay.Client:
    if _client is None:
        raise RuntimeError("Razorpay client not initialised. Call init_razorpay() first.")
    return _client


async def create_payment_link(search_id: str, employer_phone: str,
                                amount_paise: int = 2000) -> dict | None:
    """
    Create a Razorpay payment link for an employer search.
    Returns dict with 'short_url' and 'id' on success, None on failure.
    """
    try:
        payload = {
            "amount": amount_paise,
            "currency": "INR",
            "description": "NaukriSaathi — Worker Search",
            "notes": {
                "search_id": search_id,
                "employer_phone": employer_phone,
            },
            "notify": {
                "sms": False,
                "email": False,
            },
            "reminder_enable": False,
            "callback_url": f"{_app_base_url}/payment-callback",
            "callback_method": "get",
        }
        result = await asyncio.to_thread(get_client().payment_link.create, payload)
        log_info(logger, "Payment link created",
                 link_id=result.get("id"), search_id=search_id,
                 short_url=result.get("short_url"))
        return {
            "id": result.get("id"),
            "short_url": result.get("short_url"),
            "amount": result.get("amount"),
        }
    except Exception as e:
        log_error(logger, "Failed to create payment link",
                  search_id=search_id, error=str(e))
        return None


def verify_payment_signature(payment_link_id: str, payment_link_reference_id: str,
                              payment_link_status: str, razorpay_payment_id: str,
                              signature: str) -> bool:
    """
    Verify Razorpay Payment Link callback_url (GET redirect) signature.
    Per Razorpay docs, callback redirects are signed with KEY_SECRET
    (NOT webhook_secret, which is only for server-to-server POST webhooks).
    """
    if not _key_secret or not signature:
        log_error(logger, "Payment signature check failed: missing key secret or signature")
        return False
    try:
        message = f"{payment_link_id}|{payment_link_reference_id}|{payment_link_status}|{razorpay_payment_id}"
        expected = hmac.new(
            _key_secret.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
    except Exception as e:
        log_error(logger, "Signature verification failed", error=str(e))
        return False


def verify_webhook_signature(body: bytes, signature: str) -> bool:
    """Verify Razorpay server-to-server webhook POST signature using WEBHOOK_SECRET."""
    if not _webhook_secret or not signature:
        log_error(logger, "Webhook signature check failed: missing webhook secret or signature")
        return False
    try:
        expected = hmac.new(
            _webhook_secret.encode("utf-8"),
            body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
    except Exception as e:
        log_error(logger, "Webhook signature verification failed", error=str(e))
        return False
