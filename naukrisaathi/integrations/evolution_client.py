"""
Evolution API client — WhatsApp messaging for Phase 1.
Handles sending text messages, downloading media, etc.
"""

import base64
import json

import httpx
from utils.logger import get_logger, log_info, log_error

logger = get_logger("integrations.evolution")

_base_url: str = ""
_api_key: str = ""
_instance: str = ""


def init_evolution(base_url: str, api_key: str, instance: str):
    """Initialise Evolution API client."""
    global _base_url, _api_key, _instance
    _base_url = base_url.rstrip("/")
    _api_key = api_key
    _instance = instance
    log_info(logger, "Evolution client initialised", base_url=_base_url, instance=_instance)


def _headers() -> dict:
    return {"apikey": _api_key, "Content-Type": "application/json"}


async def get_connection_state() -> str | None:
    """
    Return the WhatsApp instance connection state: 'open' (linked & healthy),
    'connecting' (QR needs scanning / reconnecting), 'close' (de-linked), or
    None if the Evolution API itself is unreachable. Used by the watchdog.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{_base_url}/instance/connectionState/{_instance}",
                headers=_headers(),
            )
            response.raise_for_status()
            data = response.json()
            # Evolution v2: {"instance": {"instanceName": ..., "state": "open"}}
            inst = data.get("instance", {})
            if isinstance(inst, dict) and inst.get("state"):
                return inst["state"]
            return data.get("state")
    except Exception as e:
        log_error(logger, "Evolution connectionState check failed", error=str(e))
        return None


async def send_text(phone: str, text: str) -> bool:
    """Send a text message via Evolution API."""
    try:
        jid = f"{phone}@s.whatsapp.net"
        payload = {
            "number": jid,
            "text": text,
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{_base_url}/message/sendText/{_instance}",
                headers=_headers(),
                json=payload,
            )
            response.raise_for_status()
            log_info(logger, "Evolution text sent", phone=phone, text_len=len(text))
            return True
    except Exception as e:
        log_error(logger, "Evolution send_text failed", phone=phone, error=str(e))
        return False


async def send_typing(phone: str, duration_ms: int = 12000) -> bool:
    """
    Show WhatsApp's native "typing…" indicator to the user while we process.
    Evolution v2: POST /chat/sendPresence — the indicator runs for
    ``duration_ms`` or until our next message clears it, whichever is first.
    Fire-and-forget quality: failures are logged softly and never block.
    """
    try:
        payload = {
            "number": f"{phone}@s.whatsapp.net",
            "delay": duration_ms,
            "presence": "composing",
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{_base_url}/chat/sendPresence/{_instance}",
                headers=_headers(),
                json=payload,
            )
            response.raise_for_status()
            return True
    except Exception as e:
        # Non-critical UX nicety — a failed indicator must never stop a reply.
        log_error(logger, "Evolution send_typing failed", phone=phone, error=str(e))
        return False


async def send_image(phone: str, image_url: str, caption: str = "") -> bool:
    """Send an image by public URL via Evolution API."""
    try:
        jid = f"{phone}@s.whatsapp.net"
        payload = {
            "number": jid,
            "mediatype": "image",
            "media": image_url,
            "caption": caption,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{_base_url}/message/sendMedia/{_instance}",
                headers=_headers(),
                json=payload,
            )
            response.raise_for_status()
            log_info(logger, "Evolution image sent", phone=phone)
            return True
    except Exception as e:
        log_error(logger, "Evolution send_image failed", phone=phone, error=str(e))
        return False


async def send_audio(phone: str, audio_url: str) -> bool:
    """Send a voice note by public URL via Evolution API."""
    try:
        jid = f"{phone}@s.whatsapp.net"
        payload = {
            "number": jid,
            "audio": audio_url,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{_base_url}/message/sendWhatsAppAudio/{_instance}",
                headers=_headers(),
                json=payload,
            )
            response.raise_for_status()
            log_info(logger, "Evolution audio sent", phone=phone)
            return True
    except Exception as e:
        log_error(logger, "Evolution send_audio failed", phone=phone, error=str(e))
        return False


async def download_media(media_url: str) -> bytes | None:
    """Download media (voice note, image) from WhatsApp via Evolution API."""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(media_url, headers=_headers())
            response.raise_for_status()
            log_info(logger, "Evolution media downloaded", size=len(response.content))
            return response.content
    except Exception as e:
        log_error(logger, "Evolution media download failed", url=media_url, error=str(e))
        return None


async def get_media_base64(message_id: str) -> bytes | None:
    """Get media in base64 from Evolution API v2.x using message ID, then decode."""
    try:
        # Evolution v2.3.7+: POST with JSON body containing the message key
        payload = {
            "message": {
                "key": {
                    "id": message_id
                }
            },
            "convertToMp4": False,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{_base_url}/chat/getBase64FromMediaMessage/{_instance}",
                headers=_headers(),
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
            media_b64 = data.get("base64", "")
            if media_b64:
                decoded = base64.b64decode(media_b64)
                log_info(logger, "Evolution base64 media decoded",
                         message_id=message_id, size=len(decoded))
                return decoded
            log_error(logger, "Evolution getBase64 returned empty base64",
                      message_id=message_id)
            return None
    except Exception as e:
        log_error(logger, "Evolution getBase64 failed", message_id=message_id, error=str(e))
        return None


def parse_webhook(payload: dict) -> dict | None:
    """
    Parse Evolution API webhook payload into a standardised message dict.
    Returns None if message should be ignored (e.g., fromMe=True, group messages).
    """
    try:
        event = payload.get("event", "")

        log_info(logger, "Evolution webhook raw payload",
                 event=event,
                 payload_preview=json.dumps(payload, ensure_ascii=False, default=str)[:2000])

        if event != "messages.upsert":
            return None

        data = payload.get("data", {})

        # Evolution API v2 sometimes wraps data in a list — handle both
        if isinstance(data, list):
            data = data[0] if data else {}

        key = data.get("key", {})

        # Ignore bot's own messages
        if key.get("fromMe", False):
            return None

        remote_jid = key.get("remoteJid", "")

        # Ignore group messages
        if not remote_jid or "@g.us" in remote_jid:
            return None

        # v2.3.7+: remoteJid is always the real @s.whatsapp.net JID.
        # Guard: drop any residual @lid JIDs defensively.
        if "@lid" in remote_jid:
            log_error(logger, "Unexpected @lid JID on Evolution 2.3.7+ — dropping",
                      remote_jid=remote_jid)
            return None

        message = data.get("message", {})
        message_id = key.get("id", "")
        push_name = data.get("pushName", "")

        # Determine message type and extract content
        msg_type = "text"
        content = ""
        media_url = None

        if "conversation" in message:
            content = message["conversation"]
        elif "extendedTextMessage" in message:
            content = message["extendedTextMessage"].get("text", "")
        elif "audioMessage" in message:
            msg_type = "audio"
            media_url = message["audioMessage"].get("url")
        elif "imageMessage" in message:
            msg_type = "image"
            media_url = message["imageMessage"].get("url")
        else:
            for k, v in message.items():
                if isinstance(v, dict) and "text" in v:
                    content = v["text"]
                    break
                elif isinstance(v, str) and k not in ("messageContextInfo",):
                    content = v
                    break

        return {
            "phone_raw": remote_jid.split("@")[0],
            "message_id": message_id,
            "push_name": push_name,
            "type": msg_type,
            "text": content,
            "media_url": media_url,
            "platform": "evolution",
        }
    except Exception as e:
        log_error(logger, "Evolution webhook parse failed", error=str(e))
        return None
