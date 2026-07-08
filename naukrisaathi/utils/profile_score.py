"""
Worker profile completeness scoring.

Produces a 0–100 score indicating how complete and discoverable a worker's
profile is. Drives two things:

  1. A nudge message sent to workers with incomplete profiles suggesting
     which fields to fill in to improve their visibility to employers.
  2. An admin analytics histogram showing the profile-health distribution
     across the worker base — used to prioritize outreach campaigns.

Scoring weights reflect matching-engine importance:
  - canonical_skill  : 20  (required — blocks most matching)
  - city             : 15  (required — blocks city filter)
  - area             : 10  (tightens geo-ranking)
  - name             :  8  (required — shown in results)
  - experience_years : 10  (displayed in results, influences trust)
  - languages        : 10  (enables language preference filtering)
  - skills (multi)   : 10  (unlocks cross-skill matching)
  - latitude/lng     : 10  (enables accurate geo-distance)
  - photo_url        :  4  (nice to have, builds trust)
  - embedding        :  3  (auto-generated, rarely missing)
"""

from __future__ import annotations

from typing import Iterable

# Weight table — must sum to 100.
_WEIGHTS: dict[str, int] = {
    "canonical_skill": 20,
    "city": 15,
    "area": 10,
    "name": 8,
    "experience_years": 10,
    "languages": 10,
    "multi_skill": 10,   # >1 entry in the skills array
    "geo": 10,           # latitude AND longitude
    "photo_url": 4,
    "embedding": 3,
}

assert sum(_WEIGHTS.values()) == 100, "Profile score weights must sum to 100"


def _non_empty_string(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _non_empty_list(v) -> bool:
    return isinstance(v, (list, tuple)) and len(v) > 0


def calculate_profile_score(worker: dict) -> dict:
    """
    Return a dict with:
      - score      : int 0-100
      - missing    : list of weight keys that weren't credited
      - present    : list of weight keys that were credited
      - band       : 'poor' | 'fair' | 'good' | 'excellent'
    """
    if not worker:
        return {"score": 0, "missing": list(_WEIGHTS.keys()),
                "present": [], "band": "poor"}

    present: list[str] = []
    missing: list[str] = []

    # Simple string fields
    for key in ("canonical_skill", "city", "area", "name", "photo_url"):
        if _non_empty_string(worker.get(key)):
            present.append(key)
        else:
            missing.append(key)

    # experience_years: int, None, or 0 — we credit anything non-None since
    # 0 is a valid answer (new worker). The nudge only triggers when the
    # field is totally unset.
    if worker.get("experience_years") is not None:
        present.append("experience_years")
    else:
        missing.append("experience_years")

    # languages: non-empty list
    if _non_empty_list(worker.get("languages")):
        present.append("languages")
    else:
        missing.append("languages")

    # multi_skill: more than one entry in skills array
    skills_list = worker.get("skills") or []
    if isinstance(skills_list, (list, tuple)) and len(skills_list) > 1:
        present.append("multi_skill")
    else:
        missing.append("multi_skill")

    # geo: both lat and lng set
    if worker.get("latitude") is not None and worker.get("longitude") is not None:
        present.append("geo")
    else:
        missing.append("geo")

    # embedding: non-empty vector
    emb = worker.get("embedding")
    if emb and (isinstance(emb, (list, tuple)) and len(emb) > 0):
        present.append("embedding")
    else:
        missing.append("embedding")

    score = sum(_WEIGHTS[k] for k in present)
    return {
        "score": score,
        "missing": missing,
        "present": present,
        "band": _band(score),
    }


def _band(score: int) -> str:
    if score >= 85:
        return "excellent"
    if score >= 65:
        return "good"
    if score >= 40:
        return "fair"
    return "poor"


# Human-readable nudge labels — shown in the completion message.
# Keep these short; they're inlined into the WhatsApp text.
_NUDGE_LABELS: dict[str, dict[str, str]] = {
    "experience_years": {
        "hindi": "अनुभव (कितने साल)",
        "english": "experience (years)",
        "hinglish": "experience (kitne saal)",
        "punjabi": "experience (kitne saal)",
        "marathi": "अनुभव (किती वर्षे)",
    },
    "languages": {
        "hindi": "भाषाएं",
        "english": "languages you speak",
        "hinglish": "languages jo aap bolte ho",
        "punjabi": "languages jo tusi bolde ho",
        "marathi": "तुम्ही बोलता त्या भाषा",
    },
    "area": {
        "hindi": "मोहल्ला / area",
        "english": "neighbourhood / area",
        "hinglish": "mohalla / area",
        "punjabi": "mohalla / area",
        "marathi": "परिसर / area",
    },
    "multi_skill": {
        "hindi": "दूसरा काम जो आप करते हो",
        "english": "a second skill you do",
        "hinglish": "doosra kaam jo aap karte ho",
        "punjabi": "dooja kaam jo tusi karde ho",
        "marathi": "तुम्ही करता ते दुसरे काम",
    },
    "photo_url": {
        "hindi": "अपनी फोटो",
        "english": "your photo",
        "hinglish": "apni photo",
        "punjabi": "apni photo",
        "marathi": "तुमचा photo",
    },
}


def _nudgeable_missing(missing: Iterable[str]) -> list[str]:
    """
    Filter out missing fields that the worker can't fix via a direct
    message (e.g. embedding is auto-generated, geo requires valid area).
    """
    nudgeable = []
    for key in missing:
        if key in _NUDGE_LABELS:
            nudgeable.append(key)
    return nudgeable


def get_completeness_nudge(worker: dict, language: str = "hinglish") -> str | None:
    """
    Return a short nudge message suggesting 1–3 missing fields, or None
    if the profile is already good enough or nothing useful is missing.

    Appended to the registration-complete message. Worker can send UPDATE
    later to fill them in.
    """
    score_info = calculate_profile_score(worker)
    band = score_info["band"]
    if band in ("good", "excellent"):
        return None

    nudgeable = _nudgeable_missing(score_info["missing"])
    if not nudgeable:
        return None

    lang = language.lower().strip()
    if lang not in ("hindi", "english", "hinglish", "punjabi", "marathi"):
        lang = "hinglish"

    labels = [_NUDGE_LABELS[k].get(lang) or _NUDGE_LABELS[k]["hinglish"]
              for k in nudgeable[:3]]
    fields_text = ", ".join(labels)

    score = score_info["score"]

    if lang == "hindi":
        return (
            f"\n\n*प्रोफ़ाइल {score}% पूरी है*\n"
            f"इन्हें भी जोड़ें ज़्यादा employer तक पहुंचने के लिए:\n"
            f"• {fields_text}\n\n"
            f"बाद में जोड़ने के लिए *UPDATE* भेजें।"
        )
    if lang == "english":
        return (
            f"\n\n*Profile is {score}% complete*\n"
            f"Add these to reach more employers:\n"
            f"• {fields_text}\n\n"
            f"Send *UPDATE* anytime to fill them in."
        )
    if lang == "marathi":
        return (
            f"\n\n*Profile {score}% पूर्ण आहे*\n"
            f"जास्त employers पर्यंत पोहोचण्यासाठी हे पण जोडा:\n"
            f"• {fields_text}\n\n"
            f"नंतर जोडण्यासाठी *UPDATE* पाठवा."
        )
    if lang == "punjabi":
        return (
            f"\n\n*Profile {score}% poori hai*\n"
            f"Eh vi add karo zyada employers tak pahunchan layi:\n"
            f"• {fields_text}\n\n"
            f"Baad vich add karan layi *UPDATE* bhejo."
        )
    return (
        f"\n\n*Profile {score}% complete hai*\n"
        f"Ye bhi add karo zyada employers tak pahunchne ke liye:\n"
        f"• {fields_text}\n\n"
        f"Baad mein add karne ke liye *UPDATE* bhejein."
    )


def score_band_distribution(workers: list[dict]) -> dict:
    """
    Aggregate profile score bands across a worker list.
    Used by the admin analytics page to render a histogram.
    Returns a dict with counts per band + average score.
    """
    bands = {"poor": 0, "fair": 0, "good": 0, "excellent": 0}
    total_score = 0
    n = 0
    for w in workers:
        info = calculate_profile_score(w)
        bands[info["band"]] += 1
        total_score += info["score"]
        n += 1
    avg = round(total_score / n, 1) if n else 0
    return {
        "bands": bands,
        "total": n,
        "average_score": avg,
    }
