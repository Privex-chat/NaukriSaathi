"""
Text cleaning and utility functions.
"""

import re


def clean_text(text: str) -> str:
    """Clean user input text: strip whitespace, normalise spaces, remove zero-width chars."""
    if not text:
        return ""
    # Remove zero-width characters
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    # Normalise whitespace
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_number(text: str) -> int | None:
    """Extract first integer from text. E.g. '15 saal' → 15, 'twenty five' → 25, 'don't' → None."""
    if not text:
        return None
    # Prefer explicit digits first so phrases like "do you have 10" return 10.
    match = re.search(r"\d+", text)
    if match:
        return int(match.group())

    # Hindi/Hinglish/English number words — match longest phrases first on word boundaries
    # so "twenty five" beats "five" and "do"/"ek"/"one" never match inside "don't"/"week"/"phone".
    number_words = {
        "ek": 1, "do": 2, "teen": 3, "chaar": 4, "paanch": 5,
        "chhah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
        "gyarah": 11, "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15,
        "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20,
        "pachees": 25, "tees": 30, "chalis": 40, "pachaas": 50,
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
        "twenty": 20, "twenty five": 25, "thirty": 30, "forty": 40, "fifty": 50,
    }
    lower = text.lower().strip()
    for word, num in sorted(number_words.items(), key=lambda kv: len(kv[0]), reverse=True):
        if re.search(rf"\b{re.escape(word)}\b", lower):
            return num
    return None


def is_affirmative(text: str) -> bool:
    """Check if the user's response is affirmative (yes/ha/haan etc.)."""
    if not text:
        return False
    lower = clean_text(text).lower()
    affirmatives = {
        "ha", "haa", "haan", "han", "yes", "y", "ok", "okay", "theek",
        "theek hai", "thik", "thik hai", "sahi", "sahi hai", "confirm",
        "ji", "ji haan", "bilkul", "zaroor", "1", "ha ji",
        "हां", "हाँ", "जी", "जी हाँ", "ठीक", "ठीक है", "सही",
    }
    return lower in affirmatives


def is_negative(text: str) -> bool:
    """Check if the user's response is negative (no/nahi/naa etc.)."""
    if not text:
        return False
    lower = clean_text(text).lower()
    negatives = {
        "nahi", "nhi", "na", "naa", "no", "n", "nope", "mat",
        "galat", "wrong", "change", "nahi hai", "2",
        "नहीं", "ना", "नही", "गलत",
    }
    return lower in negatives


def truncate(text: str, max_len: int = 500) -> str:
    """Truncate text to max length with ellipsis."""
    if not text or len(text) <= max_len:
        return text or ""
    return text[:max_len] + "..."
