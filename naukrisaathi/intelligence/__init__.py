"""Intelligence package — voice pipeline, entity extraction, embeddings, skill taxonomy, geocoding."""

from intelligence.voice_pipeline import transcribe
from intelligence.entity_extractor import detect_intent, extract_entities, extract_employer_query
from intelligence.embedding_service import embed, embed_worker_profile, embed_search_query, load_model as load_embedding_model
from intelligence.skills_taxonomy import (
    SKILL_TAXONOMY, get_all_canonical_keys, get_canonical_display_name,
    resolve_skill, get_disambiguation_options,
)
from intelligence.geo_service import geocode, haversine_km, filter_by_distance, init_geo

__all__ = [
    "transcribe",
    "detect_intent", "extract_entities", "extract_employer_query",
    "embed", "embed_worker_profile", "embed_search_query", "load_embedding_model",
    "SKILL_TAXONOMY", "get_all_canonical_keys", "get_canonical_display_name",
    "resolve_skill", "get_disambiguation_options",
    "geocode", "haversine_km", "filter_by_distance", "init_geo",
]
