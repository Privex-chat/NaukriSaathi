"""
Meta WhatsApp Cloud API client — Phase 2 production WhatsApp messaging.
"""

import hashlib
import hmac
import httpx
from utils.logger import get_logger, log_info, log_error

logger = get_logger("integrations.meta")

_access_token: str = ""
_phone_number_id: str = ""
_verify_token: str = ""
BASE_URL = "https://graph.facebook.com/v19.0"


def init_meta(access_token: str, phone_number_id: str, verify_token: str):
    """Initialise Meta Cloud API client."""
    global _access_token, _phone_number_id, _verify_token
    _access_token = access_token
    _phone_number_id = phone_number_id
    _verify_token = verify_token
    log_info(logger, "Meta client initialised", phone_number_id=_phone_number_id)


def get_verify_token() -> str:
    return _verify_token


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {_access_token}",
        "Content-Type": "application/json",
    }


async def send_text(phone: str, text: str) -> bool:
    """Send text message via Meta Cloud API."""
    try:
        payload = {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "text",
            "text": {"body": text},
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{BASE_URL}/{_phone_number_id}/messages",
                headers=_headers(),
                json=payload,
            )
            response.raise_for_status()
            log_info(logger, "Meta text sent", phone=phone, text_len=len(text))
            return True
    except Exception as e:
        log_error(logger, "Meta send_text failed", phone=phone, error=str(e))
        return False


async def send_typing(phone: str, duration_ms: int = 12000) -> bool:
    """
    Meta Cloud API ties typing indicators to marking a specific inbound
    message as read (needs its message_id), which doesn't fit this
    fire-and-forget interface. No-op for now; wire it to the read-receipt
    call during the Meta migration.
    """
    return False


async def send_image(phone: str, image_url: str, caption: str = "") -> bool:
    """Send an image by public URL via Meta Cloud API."""
    try:
        image: dict = {"link": image_url}
        if caption:
            image["caption"] = caption
        payload = {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "image",
            "image": image,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{BASE_URL}/{_phone_number_id}/messages",
                headers=_headers(),
                json=payload,
            )
            response.raise_for_status()
            log_info(logger, "Meta image sent", phone=phone)
            return True
    except Exception as e:
        log_error(logger, "Meta send_image failed", phone=phone, error=str(e))
        return False


async def send_audio(phone: str, audio_url: str) -> bool:
    """Send an audio message by public URL via Meta Cloud API."""
    try:
        payload = {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "audio",
            "audio": {"link": audio_url},
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{BASE_URL}/{_phone_number_id}/messages",
                headers=_headers(),
                json=payload,
            )
            response.raise_for_status()
            log_info(logger, "Meta audio sent", phone=phone)
            return True
    except Exception as e:
        log_error(logger, "Meta send_audio failed", phone=phone, error=str(e))
        return False


async def download_media(media_id: str) -> bytes | None:
    """Download media from Meta Cloud API using media ID."""
    try:
        # Step 1: Get media URL
        async with httpx.AsyncClient(timeout=30.0) as client:
            url_response = await client.get(
                f"{BASE_URL}/{media_id}",
                headers=_headers(),
            )
            url_response.raise_for_status()
            media_url = url_response.json().get("url")

            if not media_url:
                log_error(logger, "Meta media URL not found", media_id=media_id)
                return None

            # Step 2: Download the actual media
            media_response = await client.get(
                media_url,
                headers={"Authorization": f"Bearer {_access_token}"},
            )
            media_response.raise_for_status()
            log_info(logger, "Meta media downloaded", size=len(media_response.content))
            return media_response.content
    except Exception as e:
        log_error(logger, "Meta media download failed", media_id=media_id, error=str(e))
        return None


def parse_webhook(payload: dict) -> dict | None:
    """
    Parse Meta Cloud API webhook payload into a standardised message dict.
    Returns None if the payload doesn't contain a user message.
    """
    try:
        if payload.get("object") != "whatsapp_business_account":
            return None

        entries = payload.get("entry", [])
        if not entries:
            return None

        changes = entries[0].get("changes", [])
        if not changes:
            return None

        value = changes[0].get("value", {})
        messages = value.get("messages", [])
        if not messages:
            return None

        msg = messages[0]
        contacts = value.get("contacts", [])
        push_name = ""
        if contacts:
            push_name = contacts[0].get("profile", {}).get("name", "")

        phone_raw = msg.get("from", "")
        message_id = msg.get("id", "")
        msg_type = msg.get("type", "text")

        content = ""
        media_id = None

        if msg_type == "text":
            content = msg.get("text", {}).get("body", "")
        elif msg_type == "audio":
            media_id = msg.get("audio", {}).get("id")
            msg_type = "audio"
        elif msg_type == "image":
            media_id = msg.get("image", {}).get("id")
            msg_type = "image"
        elif msg_type == "interactive":
            interactive = msg.get("interactive", {})
            itype = interactive.get("type", "")
            if itype == "button_reply":
                content = interactive.get("button_reply", {}).get("id", "")
            elif itype == "list_reply":
                content = interactive.get("list_reply", {}).get("id", "")

        return {
            "phone_raw": phone_raw,
            "message_id": message_id,
            "push_name": push_name,
            "type": msg_type,
            "text": content,
            "media_url": None,
            "media_id": media_id,
            "platform": "meta",
        }
    except Exception as e:
        log_error(logger, "Meta webhook parse failed", error=str(e))
        return None


def verify_webhook(mode: str, token: str, challenge: str) -> str | None:
    """Verify Meta webhook subscription. Returns challenge if valid, else None."""
    if mode == "subscribe" and _verify_token and token and hmac.compare_digest(token, _verify_token):
        log_info(logger, "Meta webhook verified")
        return challenge
    log_error(logger, "Meta webhook verification failed", mode=mode)
    return None


def verify_webhook_signature(body: bytes, signature_header: str, app_secret: str) -> bool:
    """Verify Meta Cloud API POST webhook X-Hub-Signature-256 header."""
    if not app_secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        app_secret.encode("utf-8"), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header)
