"""
WhatsApp message utilities — handles message length limits and splitting.
"""

MAX_WHATSAPP_LENGTH = 4000  # 4096 is the limit, leave buffer for encoding


def split_message(text: str, max_length: int = MAX_WHATSAPP_LENGTH) -> list[str]:
    """
    Split a long message into multiple WhatsApp-safe chunks.
    Splits on double newlines (paragraph boundaries) first,
    then single newlines, then by sentence.
    """
    if len(text) <= max_length:
        return [text]

    chunks = []
    remaining = text

    while remaining:
        if len(remaining) <= max_length:
            chunks.append(remaining)
            break

        # Find the best split point within max_length
        split_at = max_length

        # Try splitting at double newline (paragraph boundary)
        pos = remaining.rfind("\n\n", 0, max_length)
        if pos > max_length * 0.3:  # Don't split too early
            split_at = pos + 2

        # If no paragraph break, try single newline
        elif (pos := remaining.rfind("\n", 0, max_length)) > max_length * 0.3:
            split_at = pos + 1

        # If no newline, try sentence end
        elif (pos := remaining.rfind(". ", 0, max_length)) > max_length * 0.3:
            split_at = pos + 2

        # Last resort: split at max_length
        # (won't happen with normal content)

        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()

    return chunks
