"""
Voice note processing pipeline.
Primary: Groq Whisper Large V3 (fast, free tier).
Fallback: Local OpenAI Whisper small model (loads only if Groq fails).

Language detection: we do NOT force language="hi" because:
  - Users may speak in English, Punjabi, Marathi, or mixed Hinglish
  - Forcing Hindi causes mis-transcription of English words and place names
    (e.g. "Sector 47 Chandigarh" gets transcribed as "सेक्टर 47 चंडीगल")
  - Whisper Large V3 auto-detection is very accurate for Indian languages
  - The entity extractor downstream normalizes everything to English anyway
"""

import asyncio
import tempfile
import threading
from pathlib import Path
from integrations import groq_client
from utils.logger import get_logger, log_info, log_error, log_warning

logger = get_logger("intelligence.voice")

_local_whisper_model = None
_whisper_lock = threading.Lock()


def _detect_audio_ext(audio_bytes: bytes) -> str:
    """Infer audio container extension from magic bytes (defaults to .ogg)."""
    if audio_bytes.startswith(b"OggS"):
        return ".ogg"
    if audio_bytes.startswith(b"ID3") or (
        len(audio_bytes) >= 2 and audio_bytes[0] == 0xFF and (audio_bytes[1] & 0xE0) == 0xE0
    ):
        return ".mp3"
    if len(audio_bytes) >= 12 and audio_bytes[4:8] == b"ftyp":
        return ".m4a"
    if len(audio_bytes) >= 12 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        return ".wav"
    if audio_bytes.startswith(b"\x1a\x45\xdf\xa3"):
        return ".webm"
    return ".ogg"


def _transcribe_local_sync(audio_bytes: bytes, language: str | None, ext: str = ".ogg") -> str:
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as f:
            f.write(audio_bytes)
            tmp_path = f.name

        kwargs = {"task": "transcribe"}
        if language:
            kwargs["language"] = language
        # Serialize inference as well as model loading — shared PyTorch Whisper
        # model state is not guaranteed thread-safe across concurrent calls.
        with _whisper_lock:
            if _local_whisper_model is None:
                log_info(logger, "Loading local Whisper model (fallback)...")
                import whisper
                globals()["_local_whisper_model"] = whisper.load_model("small")
                log_info(logger, "Local Whisper model loaded")
            result = _local_whisper_model.transcribe(tmp_path, **kwargs)
        return result.get("text", "").strip()
    finally:
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)


async def transcribe(audio_bytes: bytes, language: str | None = None) -> str:
    """
    Transcribe audio bytes to text.

    ``language`` is intentionally None by default so Whisper auto-detects
    the language. This gives far better results for mixed-language voice
    notes (e.g. "plumber chahiye Sector 47 Chandigarh") because Whisper
    won't force all tokens through Hindi decoding.

    Pass an explicit BCP-47 code (e.g. "hi", "pa", "mr", "en") only when
    you know the language with certainty.

    Tries Groq Whisper first, falls back to local Whisper.
    Returns transcribed text or empty string on total failure.
    """
    if not audio_bytes:
        log_warning(logger, "Empty audio bytes received")
        return ""

    ext = _detect_audio_ext(audio_bytes)

    # Primary: Groq Whisper API (auto-detect language)
    try:
        text = await groq_client.transcribe_audio(
            audio_bytes=audio_bytes,
            filename=f"voice_note{ext}",
            language=language,   # None = auto-detect
        )
        if text:
            log_info(logger, "Transcription via Groq success", text_len=len(text))
            return text
    except Exception as e:
        log_warning(logger, "Groq transcription failed, trying local Whisper",
                    error=str(e))

    # Fallback: Local Whisper (offloaded off event loop, thread-safe)
    try:
        text = await asyncio.to_thread(_transcribe_local_sync, audio_bytes, language, ext)
        log_info(logger, "Transcription via local Whisper success", text_len=len(text))
        return text
    except Exception as e:
        log_error(logger, "Local Whisper transcription also failed", error=str(e))
        return ""