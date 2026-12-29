"""
Claude API client — fallback LLM for entity extraction and intent detection.
Used only when Groq returns low confidence or fails.
"""

import json
import httpx
from utils.logger import get_logger, log_info, log_error

logger = get_logger("integrations.claude")

_api_key: str | None = None
BASE_URL = "https://api.anthropic.com/v1/messages"
# Named CLAUDE_MODEL (not just MODEL) so grepping for "CLAUDE_MODEL" across
# the repo reveals the single source of truth without false positives from
# other LLM clients (Groq has its own MODEL constant).
CLAUDE_MODEL = "claude-sonnet-4-6"


def init_claude(api_key: str):
    """Initialise Claude with API key (empty string disables fallback)."""
    global _api_key
    _api_key = (api_key or "").strip() or None
    if _api_key:
        log_info(logger, "Claude client initialised")
    else:
        log_info(logger, "Claude client disabled (no ANTHROPIC_API_KEY)")


def is_configured() -> bool:
    """True when an Anthropic API key is configured."""
    return bool(_api_key)


async def chat_completion(system_prompt: str, user_message: str,
                           temperature: float = 0.1,
                           max_tokens: int = 1024) -> str:
    """
    Send a message to Claude API. Returns the assistant response text.
    Raises Exception on failure.
    """
    if not _api_key:
        raise RuntimeError("Claude client not initialised. Call init_claude() first.")

    headers = {
        "x-api-key": _api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": CLAUDE_MODEL,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system": system_prompt,
        "messages": [
            {"role": "user", "content": user_message},
        ],
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(BASE_URL, headers=headers, json=payload)
        if response.status_code >= 400:
            log_error(
                logger,
                "Claude chat completion HTTP error",
                model=CLAUDE_MODEL,
                status=response.status_code,
                body=(response.text or "")[:500],
            )
            response.raise_for_status()
        data = response.json()
        text = data["content"][0]["text"].strip()
        log_info(logger, "Claude chat completion success",
                 model=CLAUDE_MODEL, response_len=len(text))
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
