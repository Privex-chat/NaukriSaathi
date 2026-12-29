"""
Master skill taxonomy for Indian informal labour market.
Maps 54 canonical skill categories to all known variations across Indian languages.
This is the most important data asset in the system.

The full taxonomy is a separately licensed data asset (data/skill_taxonomy.json).
This module loads it dynamically with a fallback embedded demo taxonomy.
"""

import json
import os
import unicodedata
from pathlib import Path

from utils.logger import get_logger, log_warning

logger = get_logger("intelligence.skills_taxonomy")

# ── Taxonomy path candidates ───────────────────────────────────────────
_MODULE_DIR = Path(__file__).resolve().parent
_TAXONOMY_CANDIDATES = [
    *(
        [Path(os.environ["TAXONOMY_PATH"])]
        if os.environ.get("TAXONOMY_PATH")
        else []
    ),
    _MODULE_DIR.parent / "data" / "skill_taxonomy.json",          # naukrisaathi/data (Docker /app/data)
    _MODULE_DIR.parent.parent / "data" / "skill_taxonomy.json",   # repo-root data/ (PM2 host)
]

_EMBEDDED_DEMO: dict = {
    "plumber": {
        "canonical": "Plumber",
        "hindi_terms": ["plumber", "nalsaaz", "nal wala", "pipe wala", "नलसाज"],
        "hinglish_terms": ["plumber chahiye", "pipe ka kaam", "nal theek karo"],
        "work_descriptions": ["pipe ka kaam karta hoon", "nali theek karta", "tap repair"],
        "regional_variants": {
            "marathi": ["plumber", "नळ दुरुस्ती"],
            "punjabi": ["plumber", "nal da kaam"],
        },
        "related_skills": ["geyser_repair", "waterproofing"],
        "search_aliases": ["plumber", "pipe repair", "leakage", "tap repair", "bathroom repair"],
    },
    "electrician": {
        "canonical": "Electrician",
        "hindi_terms": ["electrician", "bijli wala", "bijli mistri", "wireman", "बिजली वाला"],
        "hinglish_terms": ["electrician chahiye", "bijli ka kaam", "wiring ka kaam"],
        "work_descriptions": ["wiring karta hoon", "light fitting", "fan installation", "bijli ka kaam karta hoon"],
        "regional_variants": {
            "marathi": ["electrician", "विजेचे काम"],
            "punjabi": ["electrician", "bijli da kaam"],
        },
        "related_skills": ["inverter_repair", "cctv_installation"],
        "search_aliases": ["electrician", "bijli", "wiring", "light", "fan"],
    },
    "maid": {
        "canonical": "Maid / House Cleaner",
        "hindi_terms": ["maid", "safai wala", "jhaadu wala", "kam wali bai", "सफाई वाला"],
        "hinglish_terms": ["maid chahiye", "safai ka kaam", "jhaadu pocha"],
        "work_descriptions": ["safai karta hoon", "jhaadu pocha karta hoon", "ghar ki safai"],
        "regional_variants": {
            "marathi": ["maid", "safai kaam"],
            "punjabi": ["maid", "safai vali"],
        },
        "related_skills": ["cook", "laundry"],
        "search_aliases": ["maid", "safai", "bai", "cleaning", "house cleaning"],
    },
    "cook": {
        "canonical": "Cook",
        "hindi_terms": ["cook", "bawarchi", "khana banane wala", "रसोइया", "खाना बनाने वाला"],
        "hinglish_terms": ["cook chahiye", "khana banana", "cooking wala"],
        "work_descriptions": ["khana pakata hoon", "cooking karta hoon", "vegetarian aur nonveg dono"],
        "regional_variants": {
            "marathi": ["cook", "स्वयंपाक"],
            "punjabi": ["cook", "khana pakanda"],
        },
        "related_skills": ["tiffin_provider"],
        "search_aliases": ["cook", "cooking", "khana", "bawarchi"],
    },
    "driver": {
        "canonical": "Driver",
        "hindi_terms": ["driver", "gaadi wala", "chauffer", "ड्राइवर", "गाड़ी वाला"],
        "hinglish_terms": ["driver chahiye", "gaadi chalata hoon"],
        "work_descriptions": ["gaadi chalata hoon", "driving karta hoon", "car driver"],
        "regional_variants": {
            "marathi": ["driver", "ड्राइवर"],
            "punjabi": ["driver", "driver vala"],
        },
        "related_skills": ["delivery_boy"],
        "search_aliases": ["driver", "driving", "gaadi driver"],
    },
    "ac_repair": {
        "canonical": "AC Repair",
        "hindi_terms": ["ac repair", "ac wala", "ac mistri", "एसी रिपेयर"],
        "hinglish_terms": ["ac repair chahiye", "ac service", "ac theek karo"],
        "work_descriptions": ["ac repair karta hoon", "ac service karta hoon", "ac fitting"],
        "regional_variants": {
            "marathi": ["ac repair", "ac kaam"],
            "punjabi": ["ac repair", "ac vala"],
        },
        "related_skills": ["fridge_repair", "washing_machine_repair"],
        "search_aliases": ["ac", "air conditioner", "ac repair", "ac service"],
    },
    "tailor": {
        "canonical": "Tailor",
        "hindi_terms": ["tailor", "darzi", "silai wala", "सिलाई वाला", "दर्जी"],
        "hinglish_terms": ["tailor chahiye", "silai ka kaam", "kapde silai"],
        "work_descriptions": ["silai karta hoon", "kapde silai karta hoon", "darzi ka kaam"],
        "regional_variants": {
            "marathi": ["tailor", "शिवणकाम"],
            "punjabi": ["tailor", "silai vala"],
        },
        "related_skills": ["beautician"],
        "search_aliases": ["tailor", "darzi", "silai", "stitching"],
    },
}

def _load_taxonomy() -> dict:
    """Load taxonomy from candidate JSON paths, falling back to embedded demo."""
    for path in _TAXONOMY_CANDIDATES:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and len(data) >= 3:
                return data
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            continue
    log_warning(logger, "Full skill_taxonomy.json not found — using 7-skill embedded demo",
                searched=[str(p) for p in _TAXONOMY_CANDIDATES])
    return _EMBEDDED_DEMO


SKILL_TAXONOMY: dict = _load_taxonomy()


def get_all_canonical_keys() -> list[str]:
    """Return list of all canonical skill keys."""
    return list(SKILL_TAXONOMY.keys())


def get_canonical_display_name(key: str) -> str:
    """Get the display name for a canonical key."""
    entry = SKILL_TAXONOMY.get(key)
    return entry["canonical"] if entry else key.replace("_", " ").title()


def _tokenize(text: str) -> list[str]:
    """
    Unicode-aware word tokenizer that preserves Indic combining marks (matras).
    Python's regex ``\\w+`` splits Devanagari/Gurmukhi words at every vowel sign
    (category M*), shattering terms like 'नलसाज' or 'बिजली वाला'.
    """
    tokens: list[str] = []
    buf: list[str] = []
    for ch in text.lower():
        cat = unicodedata.category(ch)
        if cat[0] in ("L", "M", "N"):
            buf.append(ch)
        elif buf:
            tokens.append("".join(buf))
            buf = []
    if buf:
        tokens.append("".join(buf))
    return tokens


def _norm_term(text: str) -> str:
    """Normalise a term to a space-joined lowercase token string."""
    return " ".join(_tokenize(text))


def _build_term_index() -> tuple[dict[str, str], int]:
    """
    Precompute a reverse index: normalised term → canonical skill key.
    Longer (more specific) terms win on conflict — index is built shortest
    first so longer terms overwrite.
    Returns (index, max n-gram length in tokens).
    """
    entries: list[tuple[str, str]] = []
    for key, data in SKILL_TAXONOMY.items():
        terms = [key.replace("_", " "), data["canonical"]]
        terms += data.get("hindi_terms", [])
        terms += data.get("hinglish_terms", [])
        terms += data.get("work_descriptions", [])
        terms += data.get("search_aliases", [])
        for region_terms in data.get("regional_variants", {}).values():
            terms += region_terms
        for term in terms:
            norm = _norm_term(term)
            if norm:
                entries.append((norm, key))

    entries.sort(key=lambda e: len(e[0].split()))
    index: dict[str, str] = {}
    max_len = 1
    for norm, key in entries:
        index[norm] = key
        max_len = max(max_len, len(norm.split()))
    return index, max_len


_TERM_INDEX, _MAX_TERM_TOKENS = _build_term_index()


def resolve_skill(raw_text: str) -> str | None:
    """
    Resolve raw text to a canonical skill key using whole-word n-gram
    matching against the precomputed term index. Longest n-gram wins,
    so "ac repair" beats a bare "ac" and "washing machine repair"
    beats "washing machine". No substring matching — "ac" inside
    "achha" can never false-hit.
    """
    if not raw_text:
        return None
    lower = raw_text.lower().strip()

    if lower in SKILL_TAXONOMY:
        return lower

    tokens = _tokenize(lower)
    if not tokens:
        return None

    max_n = min(_MAX_TERM_TOKENS, len(tokens))
    for n in range(max_n, 0, -1):
        for i in range(len(tokens) - n + 1):
            gram = " ".join(tokens[i:i + n])
            key = _TERM_INDEX.get(gram)
            if key:
                return key
    return None


def get_disambiguation_options(broad_category: str = "general") -> list[dict]:
    """
    Get a list of common skills for disambiguation when input is too vague.
    Returns list of dicts with 'key' and 'label'.
    """
    common_home_skills = [
        {"key": "maid", "label": "Safai / Jhaadu-pocha (Maid)"},
        {"key": "cook", "label": "Khana banana (Cook)"},
        {"key": "laundry", "label": "Kapde dhona / Press (Laundry)"},
        {"key": "babysitter", "label": "Bacha sambhalna (Babysitter / Nanny)"},
        {"key": "plumber", "label": "Plumber / Nal ka kaam"},
        {"key": "electrician", "label": "Electrician / Bijli ka kaam"},
        {"key": "painter", "label": "Painter / Rangai"},
        {"key": "carpenter", "label": "Carpenter / Lakdi ka kaam"},
        {"key": "ac_repair", "label": "AC Repair / Service"},
        {"key": "driver", "label": "Driver"},
    ]
    return common_home_skills
