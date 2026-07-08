"""
Self-check for the trust-filter + composite-ranking logic in matching/engine.py
and the n-gram skill resolver. Pure logic — no DB, no network, no model.
Heavy third-party imports are stubbed so this runs anywhere.

Usage: python -m scripts.test_matching_logic
"""

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Stub heavy/optional deps so matching.engine imports cleanly.
for name, attrs in [
    ("sentence_transformers", {"SentenceTransformer": object}),
    ("httpx", {"AsyncClient": object}),
    ("supabase", {"create_client": lambda *a, **k: None, "Client": object}),
    ("razorpay", {"Client": object}),
]:
    if name not in sys.modules:
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        sys.modules[name] = mod

from matching.engine import _apply_trust_filters, rank_workers  # noqa: E402
from intelligence.skills_taxonomy import resolve_skill  # noqa: E402
from integrations.supabase_client import _storage_path_from_public_url  # noqa: E402


def _w(**kw):
    base = {
        "id": "x", "name": "W", "phone": "911234567890",
        "canonical_skill": "maid", "city": "Chandigarh", "area": "Sector 17",
        "skills": ["maid"], "languages": ["Hindi"], "experience_years": 3,
        "gender": None, "verification_status": "none",
        "rating_sum": 0, "rating_count": 0,
        "latitude": 1.0, "longitude": 1.0,
    }
    base.update(kw)
    return base


def run() -> None:
    # ── Trust filters ──
    workers = [
        _w(id="a", gender="female", verification_status="verified"),
        _w(id="b", gender="male", verification_status="verified"),
        _w(id="c", gender=None, verification_status="none"),
    ]
    out = _apply_trust_filters(workers, "female", False)
    assert [w["id"] for w in out] == ["a"], "female filter must exclude male AND unknown"

    out = _apply_trust_filters(workers, None, True)
    assert [w["id"] for w in out] == ["a", "b"], "verified filter must exclude unverified"

    out = _apply_trust_filters(workers, "female", True)
    assert [w["id"] for w in out] == ["a"], "filters must compose"

    out = _apply_trust_filters(workers, None, False)
    assert len(out) == 3, "no filters = passthrough"

    # ── Ranking ──
    near_verified_rated = _w(id="best", _distance_km=1.0, similarity=0.8,
                             verification_status="verified",
                             rating_sum=25, rating_count=5)
    far_unverified = _w(id="worst", _distance_km=24.0, similarity=0.5)
    mid = _w(id="mid", _distance_km=5.0, similarity=0.7)

    ranked = rank_workers([far_unverified, mid, near_verified_rated])
    order = [w["id"] for w in ranked]
    assert order[0] == "best", f"verified+close+rated must rank first, got {order}"
    assert order[-1] == "worst", f"far unverified must rank last, got {order}"
    assert all("_rank_score" in w for w in ranked)

    # Badly-rated worker sinks below unrated peer (same distance/similarity)
    bad = _w(id="bad", _distance_km=5.0, similarity=0.7,
             rating_sum=5, rating_count=5)   # avg 1.0★
    unrated = _w(id="unrated", _distance_km=5.0, similarity=0.7)
    ranked = rank_workers([bad, unrated])
    assert [w["id"] for w in ranked] == ["unrated", "bad"], "1★ worker must sink"

    # ── Skill resolver (word-boundary n-grams) ──
    assert resolve_skill("AC repair chahiye") == "ac_repair"
    assert resolve_skill("mujhe accha kaam chahiye") is None  # no substring hits
    assert resolve_skill("bai chahiye") == "maid"
    assert resolve_skill("silai ka kaam") == "tailor"

    # ── Storage path derivation (erasure flow) ──
    f = _storage_path_from_public_url
    assert f("https://x.supabase.co/storage/v1/object/public/worker-media/photos/91a_1.jpg",
             "worker-media") == "photos/91a_1.jpg"
    assert f("https://x.supabase.co/storage/v1/object/public/worker-media/voice/91a.ogg?",
             "worker-media") == "voice/91a.ogg"          # trailing ? stripped
    assert f("919876543210/1720000000.jpg", "verification-ids") == \
        "919876543210/1720000000.jpg"                    # bare path passthrough
    assert f("https://other.host/unrelated/url.jpg", "worker-media") is None
    assert f("", "worker-media") is None

    print("All matching-logic checks pass")


if __name__ == "__main__":
    run()
