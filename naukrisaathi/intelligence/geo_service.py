"""
Geocoding service using OpenStreetMap Nominatim API.
Converts area/city names to lat/lng coordinates for distance-based matching.
Free, no API key needed. Rate limited to 1 request/sec.

Usage:
    lat, lng = await geocode("Sector 17", "Chandigarh")
    distance = haversine_km(lat1, lng1, lat2, lng2)
"""

import asyncio
import json
import math
import os
import tempfile
import time
from collections import OrderedDict
from pathlib import Path
from typing import Optional

import httpx
from utils.logger import get_logger, log_info, log_error, log_warning

logger = get_logger("intelligence.geo")

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "NaukriSaathi/1.2 (+https://github.com/Privex-chat/NaukriSaathi)"

# In-memory bounded LRU cache: "area|city" → (lat, lng)
_GEO_CACHE_MAX = 5000
_geo_cache: OrderedDict[str, tuple[float, float]] = OrderedDict()
_cache_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "data", "geo_cache.json")
_last_request_time: float = 0.0
_rate_lock: asyncio.Lock | None = None
_rate_lock_loop: asyncio.AbstractEventLoop | None = None
_http_client: httpx.AsyncClient | None = None
_http_client_loop: asyncio.AbstractEventLoop | None = None


def _get_http_client() -> httpx.AsyncClient:
    global _http_client, _http_client_loop
    loop = asyncio.get_running_loop()
    if _http_client is None or _http_client.is_closed or _http_client_loop is not loop:
        _http_client = httpx.AsyncClient(timeout=10.0)
        _http_client_loop = loop
    return _http_client


def _cache_put(key: str, coords: tuple[float, float]) -> None:
    if key in _geo_cache:
        _geo_cache.move_to_end(key)
    _geo_cache[key] = coords
    while len(_geo_cache) > _GEO_CACHE_MAX:
        _geo_cache.popitem(last=False)


def _get_rate_lock() -> asyncio.Lock:
    """Return a loop-aware asyncio.Lock serialising Nominatim calls."""
    global _rate_lock, _rate_lock_loop
    loop = asyncio.get_running_loop()
    if _rate_lock is None or _rate_lock_loop is not loop:
        _rate_lock = asyncio.Lock()
        _rate_lock_loop = loop
    return _rate_lock

# Service radius in km
RADIUS_MAP = {
    "local": 5.0,
    "nearby": 15.0,
    "city": 50.0,
}
DEFAULT_RADIUS_KM = 15.0


def _load_cache():
    """Load geocoding cache from disk."""
    global _geo_cache
    try:
        if Path(_cache_file).exists():
            with open(_cache_file, "r", encoding="utf-8") as f:
                raw = json.load(f)
                _geo_cache = OrderedDict(
                    (k, (float(v[0]), float(v[1])))
                    for k, v in raw.items()
                    if isinstance(v, (list, tuple)) and len(v) == 2
                )
                while len(_geo_cache) > _GEO_CACHE_MAX:
                    _geo_cache.popitem(last=False)
            log_info(logger, "Geo cache loaded", entries=len(_geo_cache))
    except Exception as e:
        log_warning(logger, "Could not load geo cache", error=str(e))
        _geo_cache = OrderedDict()


def _save_cache():
    """Persist geocoding cache atomically to disk."""
    tmp_path: str | None = None
    try:
        cache_dir = os.path.dirname(_cache_file)
        os.makedirs(cache_dir, exist_ok=True)
        snapshot = {k: list(v) for k, v in _geo_cache.items()}
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=cache_dir, suffix=".tmp", delete=False
        ) as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=2)
            tmp_path = f.name
        os.replace(tmp_path, _cache_file)
    except Exception as e:
        log_warning(logger, "Could not save geo cache", error=str(e))
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass


def init_geo():
    """Load cache at startup."""
    _load_cache()


async def close_geo() -> None:
    """Close the pooled Nominatim HTTP client on shutdown."""
    global _http_client, _http_client_loop
    if _http_client is not None and not _http_client.is_closed:
        try:
            await _http_client.aclose()
        except Exception:
            pass
    _http_client = None
    _http_client_loop = None


def _cache_key(area: str, city: str) -> str:
    """Normalise cache key."""
    parts = []
    if area:
        parts.append(area.strip().lower())
    if city:
        parts.append(city.strip().lower())
    return "|".join(parts)


async def _nominatim_lookup(query_str: str) -> tuple[float, float] | None:
    """Rate-limited single Nominatim HTTP lookup (protected by an asyncio.Lock)."""
    global _last_request_time
    async with _get_rate_lock():
        wait = max(0.0, 1.1 - (time.time() - _last_request_time))
        if wait > 0:
            await asyncio.sleep(wait)
        params = {
            "q": query_str,
            "format": "json",
            "limit": 1,
            "countrycodes": "in",
        }
        headers = {"User-Agent": USER_AGENT}
        client = _get_http_client()
        response = await client.get(NOMINATIM_URL, params=params, headers=headers)
        _last_request_time = time.time()
        response.raise_for_status()
        results = response.json()
    if results:
        return (float(results[0]["lat"]), float(results[0]["lon"]))
    return None


async def geocode(area: str | None, city: str | None) -> tuple[float, float] | None:
    """
    Geocode an area+city to (latitude, longitude).
    Uses Nominatim with caching and lock-protected rate limiting.
    Caches city fallback results under the original area|city key to avoid
    repeating failed area lookups.
    """
    if not area and not city:
        return None

    key = _cache_key(area or "", city or "")
    if key in _geo_cache:
        _geo_cache.move_to_end(key)
        return _geo_cache[key]

    query_parts = []
    if area:
        query_parts.append(area.strip())
    if city and (not area or city.strip().lower() != area.strip().lower()):
        query_parts.append(city.strip())
    query_parts.append("India")
    query_str = ", ".join(query_parts)

    try:
        coords = await _nominatim_lookup(query_str)
        if coords:
            _cache_put(key, coords)
            await asyncio.to_thread(_save_cache)
            log_info(logger, "Geocoded", query=query_str, lat=coords[0], lng=coords[1])
            return coords

        log_warning(logger, "Geocoding returned no results", query=query_str)

        # Fallback: try city only if area+city failed, and cache under area|city too.
        if area and city:
            city_key = _cache_key("", city)
            city_coords = _geo_cache.get(city_key)
            if city_coords is None:
                city_coords = await _nominatim_lookup(f"{city.strip()}, India")
                if city_coords:
                    _cache_put(city_key, city_coords)
            if city_coords:
                _cache_put(key, city_coords)
                await asyncio.to_thread(_save_cache)
                return city_coords

        return None

    except Exception as e:
        log_error(logger, "Geocoding failed", query=query_str, error=str(e))
        return None


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate distance between two lat/lng points in kilometres."""
    R = 6371.0  # Earth radius in km
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlng / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def get_radius_km(service_radius: str | None, default_km: float | None = None) -> float:
    """Get radius in km from service_radius string."""
    if service_radius and service_radius in RADIUS_MAP:
        return RADIUS_MAP[service_radius]
    return default_km or DEFAULT_RADIUS_KM


def filter_by_distance(
    workers: list[dict],
    employer_lat: float,
    employer_lng: float,
    max_radius_km: float = 15.0,
) -> list[dict]:
    """
    Filter and sort workers by distance from employer location.
    Workers without lat/lng are included but placed last.
    """
    with_distance = []
    without_coords = []

    for w in workers:
        w_lat = w.get("latitude")
        w_lng = w.get("longitude")
        if w_lat is not None and w_lng is not None:
            dist = haversine_km(employer_lat, employer_lng, w_lat, w_lng)
            worker_radius = get_radius_km(w.get("service_radius"), max_radius_km)
            # Include if within max search radius OR within worker's stated radius
            if dist <= max(max_radius_km, worker_radius):
                w_copy = dict(w)
                w_copy["_distance_km"] = round(dist, 1)
                with_distance.append(w_copy)
        else:
            # No coordinates — include but mark
            w_copy = dict(w)
            w_copy["_distance_km"] = None
            without_coords.append(w_copy)

    # Sort by distance (closest first), then append those without coordinates
    with_distance.sort(key=lambda x: x["_distance_km"])
    return with_distance + without_coords
