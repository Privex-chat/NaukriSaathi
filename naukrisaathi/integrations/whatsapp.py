"""
Unified WhatsApp interface.
Reads WHATSAPP_MODE from settings and delegates to the correct client.
All bot code calls this module — never the clients directly.

v1.2 changes:
  - Auto-splits messages exceeding WhatsApp's 4096 char limit
"""

import asyncio
from integrations import evolution_client, meta_client
from utils.logger import get_logger, log_info, log_error
from utils.message_utils import split_message

logger = get_logger("integrations.whatsapp")

_mode: str = "evolution"  # "evolution" or "meta"


def init_whatsapp(mode: str):
    """Set the WhatsApp mode. Clients must be initialised separately."""
    global _mode
    _mode = mode.lower().strip()
    log_info(logger, "WhatsApp mode set", mode=_mode)


def get_mode() -> str:
    return _mode


async def send_message(phone: str, text: str) -> bool:
    """Send a text message via the active WhatsApp provider.
    Auto-splits long messages to stay within WhatsApp's 4096 char limit."""

    chunks = split_message(text)

    for chunk in chunks:
        if _mode == "meta":
            success = await meta_client.send_text(phone, chunk)
        else:
            success = await evolution_client.send_text(phone, chunk)

        if not success:
            return False

        # Small delay between chunks to maintain delivery order
        if len(chunks) > 1:
            await asyncio.sleep(0.5)

    # Central outbound chokepoint — log every sent message (fire-and-forget).
    from integrations.supabase_client import log_message_bg
    log_message_bg(phone, "out", text, "text")
    return True


async def send_typing(phone: str, duration_ms: int = 12000,
                      live_lid: str | None = None) -> bool:
    """
    Show WhatsApp's native typing indicator instead of a "processing…"
    message. Best-effort: a failure never blocks the actual reply.
    """
    if _mode == "meta":
        return await meta_client.send_typing(phone, duration_ms)
    return await evolution_client.send_typing(phone, duration_ms, live_lid=live_lid)


def send_typing_bg(phone: str, duration_ms: int = 12000,
                   live_lid: str | None = None) -> None:
    """Fire-and-forget typing indicator that never blocks webhook processing."""
    if _mode == "meta":
        return
    evolution_client.send_typing_bg(phone, duration_ms, live_lid=live_lid)


async def send_image(phone: str, image_url: str, caption: str = "") -> bool:
    """Send an image by public URL via the active provider."""
    if _mode == "meta":
        ok = await meta_client.send_image(phone, image_url, caption)
    else:
        ok = await evolution_client.send_image(phone, image_url, caption)
    if ok:
        from integrations.supabase_client import log_message_bg
        log_message_bg(phone, "out", f"[image] {caption}".strip(), "image")
    return ok


async def send_audio(phone: str, audio_url: str) -> bool:
    """Send an audio/voice message by public URL via the active provider."""
    if _mode == "meta":
        ok = await meta_client.send_audio(phone, audio_url)
    else:
        ok = await evolution_client.send_audio(phone, audio_url)
    if ok:
        from integrations.supabase_client import log_message_bg
        log_message_bg(phone, "out", "[audio]", "audio")
    return ok


async def download_media(media_url: str | None = None,
                          media_id: str | None = None,
                          message_id: str | None = None,
                          message_key: dict | None = None) -> bytes | None:
    """Download media from WhatsApp. Uses the appropriate client method."""
    if _mode == "meta":
        if media_id:
            return await meta_client.download_media(media_id)
        return None
    else:
        # Evolution: use base64 endpoint FIRST (direct URLs are encrypted on v2.x)
        if message_id:
            remote_jid = message_key.get("remoteJid") if isinstance(message_key, dict) else None
            from_me = bool(message_key.get("fromMe", False)) if isinstance(message_key, dict) else False
            data = await evolution_client.get_media_base64(
                message_id, remote_jid=remote_jid, from_me=from_me,
            )
            if data:
                return data
        # Fallback: try direct URL (may work on some setups)
        if media_url:
            data = await evolution_client.download_media(media_url)
            if data:
                return data
        return None


def parse_webhook_all(payload: dict) -> list[dict]:
    """Parse incoming webhook payload into 0 or more standardised messages."""
    if _mode == "meta":
        parsed = meta_client.parse_webhook(payload)
        return [parsed] if parsed else []
    return evolution_client.parse_webhook_all(payload)


def parse_webhook(payload: dict) -> dict | None:
    """Parse incoming webhook payload from the active provider."""
    items = parse_webhook_all(payload)
    return items[0] if items else None
