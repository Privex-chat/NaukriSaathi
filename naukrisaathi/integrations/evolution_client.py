"""
Evolution API client — WhatsApp messaging (v2.3.x / v2.4.x).
Handles sending text/media/typing presence, downloading media, and webhook parsing.
"""

from __future__ import annotations

import asyncio
import base64
import json
from collections import OrderedDict
from urllib.parse import urlparse

import httpx
from utils.logger import get_logger, log_debug, log_info, log_error, log_warning
from utils.phone import normalise_phone

logger = get_logger("integrations.evolution")

_base_url: str = ""
_api_key: str = ""
_instance: str = ""

# Loop-aware pooled HTTP client (safe across FastAPI and short-lived cron scripts).
_http_client: httpx.AsyncClient | None = None
_http_client_loop: asyncio.AbstractEventLoop | None = None

# Live phone -> @lid cache (populated from webhook payloads / messages.update)
# and outbound message_id -> phone correlation map for messages.update.
_LID_CACHE_MAX = 5000
_OUTBOUND_MAP_MAX = 5000
_lid_cache: OrderedDict[str, str] = OrderedDict()
_outbound_msg_phones: OrderedDict[str, str] = OrderedDict()

# Track background tasks so Python's GC cannot drop them mid-flight.
_bg_tasks: set[asyncio.Task] = set()
_active_typing_tasks: dict[str, tuple[asyncio.Task, int]] = {}
_MAX_MEDIA_DOWNLOAD_BYTES = 12 * 1024 * 1024  # 12 MB safety ceiling before format validation

_IMAGE_MIMETYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

_WRAPPER_MESSAGE_KEYS = (
    "ephemeralMessage",
    "viewOnceMessage",
    "viewOnceMessageV2",
    "viewOnceMessageV2Extension",
    "documentWithCaptionMessage",
    "editedMessage",
)

_IGNORED_MESSAGE_KEYS = {
    "reactionMessage",
    "protocolMessage",
    "senderKeyDistributionMessage",
    "stickerMessage",
    "locationMessage",
    "liveLocationMessage",
    "contactMessage",
    "contactsArrayMessage",
    "pollCreationMessage",
    "pollCreationMessageV2",
    "pollCreationMessageV3",
    "pollUpdateMessage",
    "messageContextInfo",
}


def init_evolution(base_url: str, api_key: str, instance: str):
    """Initialise Evolution API client."""
    global _base_url, _api_key, _instance
    _base_url = base_url.rstrip("/")
    _api_key = api_key
    _instance = instance
    log_info(logger, "Evolution client initialised", base_url=_base_url, instance=_instance)


async def close_evolution() -> None:
    """Close the pooled HTTP client (called on app shutdown)."""
    global _http_client, _http_client_loop
    if _http_client is not None and not _http_client.is_closed:
        try:
            await _http_client.aclose()
        except Exception:
            pass
    _http_client = None
    _http_client_loop = None


def _get_http_client() -> httpx.AsyncClient:
    """Return a pooled AsyncClient bound to the current running event loop."""
    global _http_client, _http_client_loop
    loop = asyncio.get_running_loop()
    if _http_client is None or _http_client.is_closed or _http_client_loop is not loop:
        _http_client = httpx.AsyncClient(timeout=30.0)
        _http_client_loop = loop
    return _http_client


def _headers() -> dict:
    return {"apikey": _api_key, "Content-Type": "application/json"}


def _format_exc(e: Exception) -> str:
    """Never log an empty error string (e.g. httpx.ReadTimeout(''))."""
    if isinstance(e, httpx.HTTPStatusError):
        body = (e.response.text or "")[:300]
        return f"HTTP {e.response.status_code}: {body}" if body else f"HTTP {e.response.status_code}"
    msg = str(e)
    return f"{type(e).__name__}: {msg}" if msg else type(e).__name__


def _is_license_required(response: httpx.Response) -> bool:
    return response.status_code == 503 and "LICENSE_REQUIRED" in (response.text or "")


def _is_same_origin(url: str) -> bool:
    """True only if ``url`` points to the configured Evolution API origin."""
    if not url or not _base_url:
        return False
    parsed = urlparse(url)
    base = urlparse(_base_url)
    return (
        parsed.scheme in ("http", "https")
        and parsed.scheme == base.scheme
        and parsed.netloc == base.netloc
    )


def _track_bg_task(coro) -> asyncio.Task | None:
    try:
        task = asyncio.get_running_loop().create_task(coro)
    except RuntimeError:
        coro.close()
        return None
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)
    return task


def _remember_outbound_message(key_id: str | None, phone: str) -> None:
    if not key_id or not phone:
        return
    if key_id in _outbound_msg_phones:
        _outbound_msg_phones.move_to_end(key_id)
    _outbound_msg_phones[key_id] = phone
    while len(_outbound_msg_phones) > _OUTBOUND_MAP_MAX:
        _outbound_msg_phones.popitem(last=False)


def _extract_outbound_key_id(response: httpx.Response) -> str | None:
    try:
        data = response.json()
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    key = data.get("key")
    if isinstance(key, dict) and key.get("id"):
        return str(key["id"])
    return None


def _cache_lid_in_memory(phone: str, lid: str) -> bool:
    """Update live in-memory phone -> @lid cache. Returns True if newly added or changed."""
    if not phone or not lid or not lid.endswith("@lid"):
        return False
    changed = _lid_cache.get(phone) != lid
    if phone in _lid_cache:
        _lid_cache.move_to_end(phone)
    _lid_cache[phone] = lid
    while len(_lid_cache) > _LID_CACHE_MAX:
        _lid_cache.popitem(last=False)
    return changed


async def _persist_lid(phone: str, lid: str) -> None:
    from integrations.supabase_client import upsert_whatsapp_lid
    await upsert_whatsapp_lid(phone, lid)


def _record_lid(phone_or_raw: str, lid: str) -> None:
    """Record a live phone -> @lid mapping and persist to Supabase if changed."""
    phone = normalise_phone(phone_or_raw)
    if not phone or not lid or not lid.endswith("@lid"):
        return
    if _cache_lid_in_memory(phone, lid):
        log_debug(logger, "Cached live WhatsApp LID", phone=phone, lid=lid)
        _track_bg_task(_persist_lid(phone, lid))


async def _delete_lid(phone: str, lid: str) -> None:
    from integrations.supabase_client import delete_whatsapp_lid
    await delete_whatsapp_lid(phone, lid=lid)


def _evict_lid(phone: str, lid: str) -> None:
    if _lid_cache.get(phone) == lid:
        _lid_cache.pop(phone, None)
    _track_bg_task(_delete_lid(phone, lid))


def _strip_jid_user(jid: str) -> str:
    """Extract bare user/phone part from JID, removing any :device suffix."""
    return jid.split("@", 1)[0].split(":", 1)[0]


async def _resolve_typing_target(phone: str, live_lid: str | None = None) -> tuple[str, bool]:
    """
    Resolve the JID for /chat/sendPresence.
    Priority: explicit live @lid -> in-memory live cache -> Supabase fallback -> @s.whatsapp.net.
    Returns (target_jid, is_lid).
    """
    if live_lid and live_lid.endswith("@lid"):
        _record_lid(phone, live_lid)
        return live_lid, True

    cached = _lid_cache.get(phone)
    if cached:
        _lid_cache.move_to_end(phone)
        return cached, True

    from integrations.supabase_client import get_whatsapp_lid
    stored = await get_whatsapp_lid(phone)
    if stored:
        _cache_lid_in_memory(phone, stored)
        log_debug(logger, "Using persisted @lid fallback for typing", phone=phone, lid=stored)
        return stored, True

    return f"{phone}@s.whatsapp.net", False


def _infer_image_meta(image_url: str) -> tuple[str, str]:
    path = urlparse(image_url).path or ""
    filename = path.rsplit("/", 1)[-1] if "/" in path else path
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    mimetype = _IMAGE_MIMETYPES.get(ext, "image/jpeg")
    if not filename or not ext:
        filename = "image.jpg"
    return mimetype, filename


def _unwrap_message(message: dict) -> dict:
    """Unwrap nested WhatsApp container messages (ephemeral, viewOnce, edited, etc.)."""
    current = message if isinstance(message, dict) else {}
    for _ in range(4):
        unwrapped = None
        for wrapper_key in _WRAPPER_MESSAGE_KEYS:
            container = current.get(wrapper_key)
            if isinstance(container, dict) and isinstance(container.get("message"), dict):
                unwrapped = container["message"]
                break
        if unwrapped is None:
            break
        current = unwrapped
    return current


def _handle_messages_update(data) -> None:
    """Correlate outbound message keyId -> phone -> @lid from messages.update events."""
    items = data if isinstance(data, list) else [data]
    for item in items:
        if not isinstance(item, dict):
            continue
        key = item.get("key") if isinstance(item.get("key"), dict) else {}
        key_id = item.get("keyId") or key.get("id") or ""
        remote_jid = item.get("remoteJid") or key.get("remoteJid") or ""
        if key_id and isinstance(remote_jid, str) and remote_jid.endswith("@lid"):
            phone = _outbound_msg_phones.get(str(key_id))
            if phone:
                _record_lid(phone, remote_jid)


async def get_connection_state() -> str | None:
    """
    Return the WhatsApp instance connection state: 'open' (linked & healthy),
    'connecting' (QR needs scanning / reconnecting), 'close' (de-linked),
    'license_required' (Evolution v2.4.0 503 LICENSE_REQUIRED), or
    None if the Evolution API itself is unreachable. Used by the watchdog.
    """
    try:
        client = _get_http_client()
        response = await client.get(
            f"{_base_url}/instance/connectionState/{_instance}",
            headers=_headers(),
            timeout=10.0,
        )
        if _is_license_required(response):
            log_error(logger, "Evolution API v2.4.0 requires license activation (503 LICENSE_REQUIRED)")
            return "license_required"
        response.raise_for_status()
        data = response.json()
        # Evolution v2: {"instance": {"instanceName": ..., "state": "open"}}
        inst = data.get("instance", {})
        if isinstance(inst, dict) and inst.get("state"):
            return inst["state"]
        return data.get("state")
    except Exception as e:
        log_error(logger, "Evolution connectionState check failed", error=_format_exc(e))
        return None


async def send_text(phone: str, text: str) -> bool:
    """Send a text message via Evolution API."""
    try:
        jid = f"{phone}@s.whatsapp.net"
        payload = {
            "number": jid,
            "text": text,
        }
        client = _get_http_client()
        response = await client.post(
            f"{_base_url}/message/sendText/{_instance}",
            headers=_headers(),
            json=payload,
            timeout=15.0,
        )
        if _is_license_required(response):
            log_error(logger, "Evolution API license activation required (503 LICENSE_REQUIRED)")
            return False
        response.raise_for_status()
        _remember_outbound_message(_extract_outbound_key_id(response), phone)
        log_info(logger, "Evolution text sent", phone=phone, text_len=len(text))
        return True
    except Exception as e:
        log_error(logger, "Evolution send_text failed", phone=phone, error=_format_exc(e))
        return False


async def send_typing(phone: str, duration_ms: int = 12000,
                      live_lid: str | None = None) -> bool:
    """
    Show WhatsApp's native "typing…" indicator while we process.
    Evolution v2 holds /chat/sendPresence open for ``delay`` ms, so the HTTP
    timeout must exceed ``duration_ms``. Prefer send_typing_bg() on webhook
    paths so replies and webhook ACKs are never stalled.
    """
    target_jid, used_lid = await _resolve_typing_target(phone, live_lid=live_lid)
    timeout_s = max(15.0, (duration_ms / 1000.0) + 5.0)
    client = _get_http_client()

    async def _post_presence(jid: str) -> httpx.Response:
        payload = {
            "number": jid,
            "delay": duration_ms,
            "presence": "composing",
        }
        return await client.post(
            f"{_base_url}/chat/sendPresence/{_instance}",
            headers=_headers(),
            json=payload,
            timeout=timeout_s,
        )

    try:
        response = await _post_presence(target_jid)
        if _is_license_required(response):
            log_error(logger, "Evolution API license activation required (503 LICENSE_REQUIRED)")
            return False
        # If a cached/stored @lid was rejected as Bad Request, evict it and fall back once.
        if used_lid and response.status_code == 400:
            log_warning(logger, "Cached @lid rejected by sendPresence — falling back to PN JID",
                        phone=phone, lid=target_jid, body=(response.text or "")[:200])
            _evict_lid(phone, target_jid)
            response = await _post_presence(f"{phone}@s.whatsapp.net")
        response.raise_for_status()
        log_debug(logger, "Evolution send_typing succeeded",
                  phone=phone, target=target_jid, duration_ms=duration_ms)
        return True
    except asyncio.CancelledError:
        raise
    except Exception as e:
        log_error(logger, "Evolution send_typing failed",
                  phone=phone, target=target_jid, error=_format_exc(e))
        return False


def send_typing_bg(phone: str, duration_ms: int = 12000,
                   live_lid: str | None = None) -> None:
    """Fire send_typing in the background without blocking webhook handling.
    Replaces a running task if the caller requests a longer duration."""
    entry = _active_typing_tasks.get(phone)
    if entry is not None:
        existing, existing_ms = entry
        if not existing.done():
            if duration_ms <= existing_ms:
                return
            existing.cancel()

    task = _track_bg_task(send_typing(phone, duration_ms, live_lid=live_lid))
    if task is None:
        return
    _active_typing_tasks[phone] = (task, duration_ms)

    def _cleanup(t: asyncio.Task) -> None:
        cur = _active_typing_tasks.get(phone)
        if cur is not None and cur[0] is t:
            _active_typing_tasks.pop(phone, None)

    task.add_done_callback(_cleanup)


async def send_image(phone: str, image_url: str, caption: str = "") -> bool:
    """Send an image by public URL via Evolution API."""
    try:
        jid = f"{phone}@s.whatsapp.net"
        mimetype, filename = _infer_image_meta(image_url)
        payload = {
            "number": jid,
            "mediatype": "image",
            "mimetype": mimetype,
            "fileName": filename,
            "media": image_url,
            "caption": caption,
        }
        client = _get_http_client()
        response = await client.post(
            f"{_base_url}/message/sendMedia/{_instance}",
            headers=_headers(),
            json=payload,
            timeout=30.0,
        )
        if _is_license_required(response):
            log_error(logger, "Evolution API license activation required (503 LICENSE_REQUIRED)")
            return False
        response.raise_for_status()
        _remember_outbound_message(_extract_outbound_key_id(response), phone)
        log_info(logger, "Evolution image sent", phone=phone)
        return True
    except Exception as e:
        log_error(logger, "Evolution send_image failed", phone=phone, error=_format_exc(e))
        return False


async def send_audio(phone: str, audio_url: str) -> bool:
    """Send a voice note by public URL via Evolution API."""
    try:
        jid = f"{phone}@s.whatsapp.net"
        payload = {
            "number": jid,
            "audio": audio_url,
        }
        client = _get_http_client()
        response = await client.post(
            f"{_base_url}/message/sendWhatsAppAudio/{_instance}",
            headers=_headers(),
            json=payload,
            timeout=30.0,
        )
        if _is_license_required(response):
            log_error(logger, "Evolution API license activation required (503 LICENSE_REQUIRED)")
            return False
        response.raise_for_status()
        _remember_outbound_message(_extract_outbound_key_id(response), phone)
        log_info(logger, "Evolution audio sent", phone=phone)
        return True
    except Exception as e:
        log_error(logger, "Evolution send_audio failed", phone=phone, error=_format_exc(e))
        return False


async def download_media(media_url: str) -> bytes | None:
    """Download media from Evolution API (never forwards apikey to foreign origins)."""
    try:
        parsed = urlparse(media_url or "")
        if parsed.scheme not in ("http", "https"):
            log_warning(logger, "Rejected non-HTTP media URL", scheme=parsed.scheme)
            return None
        headers = _headers() if _is_same_origin(media_url) else {}
        client = _get_http_client()
        async with client.stream("GET", media_url, headers=headers, timeout=30.0) as response:
            if response.status_code >= 400:
                await response.aread()
                if _is_license_required(response):
                    log_error(logger, "Evolution API license activation required (503 LICENSE_REQUIRED)")
                    return None
                response.raise_for_status()
            content_len = response.headers.get("content-length")
            if content_len and content_len.isdigit() and int(content_len) > _MAX_MEDIA_DOWNLOAD_BYTES:
                log_warning(logger, "Rejected oversized media download", content_length=int(content_len))
                return None
            chunks = bytearray()
            async for chunk in response.aiter_bytes():
                chunks.extend(chunk)
                if len(chunks) > _MAX_MEDIA_DOWNLOAD_BYTES:
                    log_warning(logger, "Aborted oversized media download", limit=_MAX_MEDIA_DOWNLOAD_BYTES)
                    return None
        data = bytes(chunks)
        log_info(logger, "Evolution media downloaded", size=len(data))
        return data
    except Exception as e:
        log_error(logger, "Evolution media download failed", error=_format_exc(e))
        return None


async def get_media_base64(message_id: str, remote_jid: str | None = None,
                           from_me: bool = False) -> bytes | None:
    """Get media in base64 from Evolution API v2.x using the message key, then decode."""
    try:
        key: dict = {"id": message_id, "fromMe": from_me}
        if remote_jid:
            key["remoteJid"] = remote_jid
        payload = {
            "message": {"key": key},
            "convertToMp4": False,
        }
        client = _get_http_client()
        response = await client.post(
            f"{_base_url}/chat/getBase64FromMediaMessage/{_instance}",
            headers=_headers(),
            json=payload,
            timeout=30.0,
        )
        if _is_license_required(response):
            log_error(logger, "Evolution API license activation required (503 LICENSE_REQUIRED)")
            return None
        response.raise_for_status()
        data = response.json()
        media_b64 = data.get("base64", "")
        if media_b64:
            max_b64_len = (_MAX_MEDIA_DOWNLOAD_BYTES * 4) // 3 + 64
            if len(media_b64) > max_b64_len:
                log_warning(logger, "Rejected oversized base64 media",
                            message_id=message_id, b64_len=len(media_b64))
                return None
            decoded = base64.b64decode(media_b64)
            if len(decoded) > _MAX_MEDIA_DOWNLOAD_BYTES:
                log_warning(logger, "Rejected oversized decoded media",
                            message_id=message_id, size=len(decoded))
                return None
            log_info(logger, "Evolution base64 media decoded",
                     message_id=message_id, size=len(decoded))
            return decoded
        log_error(logger, "Evolution getBase64 returned empty base64",
                  message_id=message_id)
        return None
    except Exception as e:
        log_error(logger, "Evolution getBase64 failed",
                  message_id=message_id, error=_format_exc(e))
        return None


def _parse_single_upsert(data: dict) -> dict | None:
    if not isinstance(data, dict):
        return None

    key = data.get("key") or {}
    if not isinstance(key, dict):
        return None

    # Ignore bot's own messages
    if key.get("fromMe", False):
        return None

    remote_jid = key.get("remoteJid", "") or ""
    remote_jid_alt = key.get("remoteJidAlt", "") or ""

    # Ignore empty or group messages
    if not remote_jid or "@g.us" in remote_jid:
        return None

    # Resolve phone JID + any live @lid present on the webhook.
    live_lid: str | None = None
    phone_jid = remote_jid
    if remote_jid.endswith("@lid"):
        live_lid = remote_jid
        if remote_jid_alt and not remote_jid_alt.endswith("@lid") and "@g.us" not in remote_jid_alt:
            phone_jid = remote_jid_alt
        else:
            log_warning(logger, "Unresolvable @lid JID without remoteJidAlt — dropping",
                        remote_jid=remote_jid)
            return None
    elif remote_jid_alt.endswith("@lid"):
        live_lid = remote_jid_alt

    phone_raw = _strip_jid_user(phone_jid)
    if live_lid:
        _record_lid(phone_raw, live_lid)

    message = _unwrap_message(data.get("message") or {})
    if not message:
        return None

    message_id = str(key.get("id", "") or "")
    push_name = data.get("pushName", "")

    msg_type = "text"
    content = ""
    media_url = None

    if "conversation" in message and isinstance(message["conversation"], str):
        content = message["conversation"]
    elif "extendedTextMessage" in message and isinstance(message["extendedTextMessage"], dict):
        content = message["extendedTextMessage"].get("text") or ""
    elif "audioMessage" in message and isinstance(message["audioMessage"], dict):
        msg_type = "audio"
        media_url = message["audioMessage"].get("url")
    elif "imageMessage" in message and isinstance(message["imageMessage"], dict):
        msg_type = "image"
        media_url = message["imageMessage"].get("url")
        content = message["imageMessage"].get("caption", "") or ""
    elif "buttonsResponseMessage" in message and isinstance(message["buttonsResponseMessage"], dict):
        btn = message["buttonsResponseMessage"]
        content = btn.get("selectedDisplayText") or btn.get("selectedButtonId") or ""
    elif "listResponseMessage" in message and isinstance(message["listResponseMessage"], dict):
        lst = message["listResponseMessage"]
        sel = lst.get("singleSelectReply") if isinstance(lst.get("singleSelectReply"), dict) else {}
        content = lst.get("title") or sel.get("selectedRowId") or ""
    else:
        for k, v in message.items():
            if k in _IGNORED_MESSAGE_KEYS:
                continue
            if isinstance(v, dict) and isinstance(v.get("text"), str) and v["text"]:
                content = v["text"]
                break
        if not content:
            log_debug(logger, "Ignoring unsupported Evolution message type",
                      keys=list(message.keys()), message_id=message_id)
            return None

    if msg_type == "text" and not content.strip():
        return None

    return {
        "phone_raw": phone_raw,
        "message_id": message_id,
        "message_key": {
            "id": message_id,
            "remoteJid": remote_jid,
            "fromMe": False,
        },
        "lid": live_lid,
        "push_name": push_name,
        "type": msg_type,
        "text": content,
        "media_url": media_url,
        "platform": "evolution",
    }


def parse_webhook_all(payload: dict) -> list[dict]:
    """
    Parse an Evolution API webhook payload into 0 or more standardised message dicts.
    Also captures live phone -> @lid mappings from messages.update events.
    """
    try:
        if not isinstance(payload, dict):
            return []

        event = payload.get("event", "")
        instance = payload.get("instance", "")

        # Guard against missing or cross-instance webhook delivery
        if _instance and instance != _instance:
            log_warning(logger, "Ignoring webhook for missing/wrong instance",
                        expected=_instance, got=instance, event=event)
            return []

        log_debug(logger, "Evolution webhook raw payload",
                  event=event,
                  payload_preview=json.dumps(payload, ensure_ascii=False, default=str)[:2000])

        data = payload.get("data", {})

        if event == "messages.update":
            _handle_messages_update(data)
            return []

        if event != "messages.upsert":
            return []

        items = data if isinstance(data, list) else [data]
        results = []
        for item in items:
            parsed = _parse_single_upsert(item)
            if parsed:
                results.append(parsed)
        return results
    except Exception as e:
        log_error(logger, "Evolution webhook parse failed", error=_format_exc(e))
        return []


def parse_webhook(payload: dict) -> dict | None:
    """Single-message wrapper kept for callers expecting dict | None."""
    items = parse_webhook_all(payload)
    return items[0] if items else None
