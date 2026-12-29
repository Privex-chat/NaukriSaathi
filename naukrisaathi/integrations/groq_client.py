"""
Groq API client — LLM (llama-3.3-70b-versatile) and Whisper transcription.
"""

import asyncio
import json
import os
import subprocess
import tempfile

import httpx
from utils.logger import get_logger, log_info, log_error

logger = get_logger("integrations.groq")

_api_key: str | None = None
BASE_URL = "https://api.groq.com/openai/v1"


def init_groq(api_key: str):
    """Initialise Groq with API key."""
    global _api_key
    _api_key = api_key
    log_info(logger, "Groq client initialised")


def _get_headers() -> dict:
    if not _api_key:
        raise RuntimeError("Groq client not initialised. Call init_groq() first.")
    return {
        "Authorization": f"Bearer {_api_key}",
        "Content-Type": "application/json",
    }


async def chat_completion(system_prompt: str, user_message: str,
                           temperature: float = 0.1,
                           max_tokens: int = 1024) -> str:
    """
    Send a chat completion request to Groq LLM.
    Returns the assistant's response text.
    Raises Exception on failure.
    """
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{BASE_URL}/chat/completions",
            headers=_get_headers(),
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        text = data["choices"][0]["message"]["content"].strip()
        log_info(logger, "Groq chat completion success",
                 model="llama-3.3-70b-versatile", response_len=len(text))
        return text


async def extract_json(system_prompt: str, user_message: str) -> dict:
    """
    Send a chat completion and parse the response as JSON.
    Raises Exception on failure or invalid JSON.
    """
    raw = await chat_completion(system_prompt, user_message, temperature=0.05)
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        cleaned = "\n".join(lines).strip()
    return json.loads(cleaned)


async def transcribe_audio(audio_bytes: bytes, filename: str = "audio.ogg",
                            language: str | None = None) -> str:
    """
    Transcribe audio using Groq's Whisper Large V3 API.

    ``language`` is optional (BCP-47 code, e.g. "hi", "en", "pa", "mr").
    When None, Whisper auto-detects the language — this is the recommended
    default for Indian-language voice notes which are often code-switched.

    Groq only accepts: mp3, mp4, mpeg, mpga, m4a, wav, webm — NOT ogg.
    We convert ogg/opus → wav using ffmpeg before uploading.
    Raises Exception on failure.
    """
    if not _api_key:
        raise RuntimeError("Groq client not initialised.")

    audio_to_send = audio_bytes
    send_filename = filename
    send_content_type = "audio/ogg"
    tmp_in_path = None
    tmp_out_path = None

    lower_name = filename.lower()
    if lower_name.endswith(".ogg") or lower_name.endswith(".opus"):
        ext = os.path.splitext(lower_name)[1] or ".ogg"
        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp_in:
                tmp_in.write(audio_bytes)
                tmp_in_path = tmp_in.name
            tmp_out_path = os.path.splitext(tmp_in_path)[0] + ".wav"
            await asyncio.to_thread(
                subprocess.run,
                ["ffmpeg", "-i", tmp_in_path, "-ar", "16000", "-ac", "1",
                 "-c:a", "pcm_s16le", tmp_out_path, "-y", "-loglevel", "quiet"],
                check=True,
                timeout=30,
            )
            with open(tmp_out_path, "rb") as f:
                audio_to_send = f.read()
            send_filename = "audio.wav"
            send_content_type = "audio/wav"
            log_info(logger, "Audio converted ogg/opus→wav for Groq",
                     original_size=len(audio_bytes), converted_size=len(audio_to_send))
        except Exception as e:
            log_error(logger, "ffmpeg conversion failed — aborting Groq upload for fallback", error=str(e))
            raise
        finally:
            for p in filter(None, [tmp_in_path, tmp_out_path]):
                try:
                    os.unlink(p)
                except Exception:
                    pass
    elif lower_name.endswith(".wav"):
        send_content_type = "audio/wav"
    elif lower_name.endswith(".mp3"):
        send_content_type = "audio/mpeg"
    elif lower_name.endswith(".m4a") or lower_name.endswith(".mp4"):
        send_content_type = "audio/mp4"
    elif lower_name.endswith(".webm"):
        send_content_type = "audio/webm"

    headers = {"Authorization": f"Bearer {_api_key}"}

    # Build form data. Only include language if explicitly set —
    # omitting it tells Whisper to auto-detect, which works better
    # for mixed Hindi/English/Punjabi voice notes.
    form_data: dict = {
        "model": "whisper-large-v3",
        "response_format": "json",
    }
    if language:
        form_data["language"] = language

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{BASE_URL}/audio/transcriptions",
            headers=headers,
            data=form_data,
            files={"file": (send_filename, audio_to_send, send_content_type)},
        )
        response.raise_for_status()
        data = response.json()
        text = data.get("text", "").strip()
        log_info(logger, "Groq transcription success", text_len=len(text),
                 language_forced=language or "auto")
        return text