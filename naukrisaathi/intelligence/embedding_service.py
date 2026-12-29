"""
IndicBERT embedding service — generates 384-dim semantic vectors for Indian languages.
Model: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
Loading controlled by EMBEDDING_LOAD_MODE env var ("startup" or "lazy").
"""

import os
import threading
from sentence_transformers import SentenceTransformer
from utils.logger import get_logger, log_info, log_error

logger = get_logger("intelligence.embedding")

_model: SentenceTransformer | None = None
_model_lock = threading.Lock()
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CACHE_DIR = "./model_cache"
EMBEDDING_DIM = 384


def load_model():
    """Download and cache the multilingual sentence-transformer model (thread-safe)."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                log_info(logger, "Loading embedding model...", model=MODEL_NAME)
                os.makedirs(CACHE_DIR, exist_ok=True)
                _model = SentenceTransformer(MODEL_NAME, cache_folder=CACHE_DIR)
                log_info(logger, "Embedding model loaded successfully")
    return _model


def get_model() -> SentenceTransformer:
    """Get the model, loading lazily if needed."""
    if _model is None:
        load_model()
    return _model


def embed(text: str) -> list[float]:
    """
    Generate a 384-dimensional embedding vector for the given text.
    Handles Hindi, Hinglish, English, and other Indian languages.
    """
    if not text or not text.strip():
        return [0.0] * EMBEDDING_DIM
    model = get_model()
    vector = model.encode(text).tolist()
    return vector


def embed_worker_profile(name: str | None, skill: str | None,
                          area: str | None, city: str | None,
                          skill_raw: str | None = None) -> list[float]:
    """
    Generate embedding for a worker's full profile description.
    Concatenates available fields into a single text for embedding.
    """
    parts = []
    if name:
        parts.append(name)
    if skill_raw:
        parts.append(skill_raw)
    elif skill:
        parts.append(skill)
    if area:
        parts.append(area)
    if city:
        parts.append(city)
    text = " ".join(parts)
    return embed(text)


def embed_search_query(skill: str, area: str | None = None,
                        city: str | None = None) -> list[float]:
    """Generate embedding for an employer search query."""
    parts = [skill]
    if area:
        parts.append(area)
    if city:
        parts.append(city)
    text = " ".join(parts)
    return embed(text)
