from __future__ import annotations

import math
from collections.abc import Iterable

from app.core.constants import (
    CITY_CENTROIDS,
    CITY_CENTROIDS_LOWER,
    DEFAULT_FALLBACK_CITY,
    OUT_OF_CITY_DISTANCE_KM,
)

EARTH_RADIUS_KM = 6371.0
AVG_DELIVERY_SPEED_KMH = 30.0
PICKUP_BUFFER_MINUTES = 3.0
MIN_TRAVEL_MINUTES = 5


def resolve_city_centroid(city: str | None) -> tuple[str, float, float]:
    """Return (display_city_name, lat, lng) with Bengaluru fallback for unknown cities."""
    cleaned = (city or "").strip()
    if not cleaned:
        lat, lng = CITY_CENTROIDS[DEFAULT_FALLBACK_CITY]
        return DEFAULT_FALLBACK_CITY, lat, lng
    hit = CITY_CENTROIDS_LOWER.get(cleaned.lower())
    if hit is not None:
        canonical_city, (lat, lng) = hit
        return canonical_city, lat, lng
    lat, lng = CITY_CENTROIDS[DEFAULT_FALLBACK_CITY]
    return cleaned, lat, lng


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute spherical Haversine distance in kilometers."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def travel_minutes(d_km: float) -> int:
    """Travel time formula: max(5, round(d_km / 30.0 * 60 + 3))."""
    if d_km < 0:
        d_km = 0.0
    return max(MIN_TRAVEL_MINUTES, round((d_km / AVG_DELIVERY_SPEED_KMH) * 60.0 + PICKUP_BUFFER_MINUTES))


def is_out_of_city(d_km: float) -> bool:
    """Informational flag when distance exceeds city threshold."""
    return d_km > OUT_OF_CITY_DISTANCE_KM


def search_eta_minutes(prep_times: Iterable[int], d_km: float) -> int:
    """Restaurant search ETA: min(matching_safe_dish_prep_minutes) + travel_minutes."""
    times = list(prep_times)
    prep = min(times) if times else 0
    return prep + travel_minutes(d_km)


def dish_eta_minutes(prep_minutes: int, d_km: float) -> int:
    """Menu dish ETA: dish.prep_minutes + travel_minutes."""
    return int(prep_minutes) + travel_minutes(d_km)


def cart_eta_minutes(prep_times: Iterable[int], d_km: float) -> int:
    """Cart / order ETA: max(item.prep_minutes for item in items) + travel_minutes."""
    times = list(prep_times)
    prep = max(times) if times else 0
    return prep + travel_minutes(d_km)
