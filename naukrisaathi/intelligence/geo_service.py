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
from pathlib import Path
from typing import Optional

import httpx
from utils.logger import get_logger, log_info, log_error, log_warning

logger = get_logger("intelligence.geo")

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "NaukriSaathi/1.0 (labour-marketplace-india)"

# In-memory cache: "area|city" → (lat, lng)
_geo_cache: dict[str, tuple[float, float]] = {}
_cache_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "data", "geo_cache.json")
_last_request_time: float = 0.0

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
                _geo_cache = {k: tuple(v) for k, v in raw.items()}
            log_info(logger, "Geo cache loaded", entries=len(_geo_cache))
    except Exception as e:
        log_warning(logger, "Could not load geo cache", error=str(e))
        _geo_cache = {}


def _save_cache():
    """Persist geocoding cache to disk."""
    try:
        os.makedirs(os.path.dirname(_cache_file), exist_ok=True)
        with open(_cache_file, "w", encoding="utf-8") as f:
            json.dump({k: list(v) for k, v in _geo_cache.items()}, f,
                      ensure_ascii=False, indent=2)
    except Exception as e:
        log_warning(logger, "Could not save geo cache", error=str(e))


def init_geo():
    """Load cache at startup."""
    _load_cache()


def _cache_key(area: str, city: str) -> str:
    """Normalise cache key."""
    parts = []
    if area:
        parts.append(area.strip().lower())
    if city:
        parts.append(city.strip().lower())
    return "|".join(parts)


async def geocode(area: str | None, city: str | None) -> tuple[float, float] | None:
    """
    Geocode an area+city to (latitude, longitude).
    Uses Nominatim with caching and rate limiting.
    Returns None if geocoding fails.
    """
    global _last_request_time

    if not area and not city:
        return None

    key = _cache_key(area or "", city or "")
    if key in _geo_cache:
        return _geo_cache[key]

    # Build query string — "area, city, India" (deduplicate if same)
    query_parts = []
    if area:
        query_parts.append(area.strip())
    if city and (not area or city.strip().lower() != area.strip().lower()):
        query_parts.append(city.strip())
    query_parts.append("India")
    query_str = ", ".join(query_parts)

    # Rate limit: 1 request per second
    import time
    now = time.time()
    wait = max(0, 1.1 - (now - _last_request_time))
    if wait > 0:
        await asyncio.sleep(wait)

    try:
        params = {
            "q": query_str,
            "format": "json",
            "limit": 1,
            "countrycodes": "in",
        }
        headers = {"User-Agent": USER_AGENT}

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(NOMINATIM_URL, params=params, headers=headers)
            _last_request_time = time.time()
            response.raise_for_status()
            results = response.json()

        if results:
            lat = float(results[0]["lat"])
            lng = float(results[0]["lon"])
            _geo_cache[key] = (lat, lng)
            _save_cache()
            log_info(logger, "Geocoded", query=query_str, lat=lat, lng=lng)
            return (lat, lng)
        else:
            log_warning(logger, "Geocoding returned no results", query=query_str)

            # Fallback: try city only if area+city failed
            if area and city:
                city_key = _cache_key("", city)
                if city_key in _geo_cache:
                    return _geo_cache[city_key]
                return await geocode(None, city)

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
