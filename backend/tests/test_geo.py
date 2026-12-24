from __future__ import annotations

import json
from pathlib import Path

from app.core.constants import CITY_CENTROIDS, DEFAULT_FALLBACK_CITY
from app.core.geo import (
    cart_eta_minutes,
    dish_eta_minutes,
    haversine_km,
    is_out_of_city,
    resolve_city_centroid,
    search_eta_minutes,
    travel_minutes,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
RESTAURANTS_JSON = REPO_ROOT / "data" / "twiggy_genie_v1" / "restaurants.json"


def test_travel_minutes_minimum_and_monotonic() -> None:
    assert travel_minutes(0.0) == 5
    assert travel_minutes(0.5) == 5
    t1 = travel_minutes(2.0)
    t5 = travel_minutes(5.0)
    t15 = travel_minutes(15.0)
    assert t1 <= t5 < t15
    assert t5 == round(5.0 / 30.0 * 60 + 3)


def test_eta_prep_time_rules() -> None:
    assert search_eta_minutes([10, 25, 15], 0.0) == 15  # min(10) + 5
    assert dish_eta_minutes(20, 0.0) == 25  # 20 + 5
    assert cart_eta_minutes([10, 25, 15], 0.0) == 30  # max(25) + 5
    assert search_eta_minutes([], 0.0) == 5


def test_out_of_city_flag_and_centroid_fallback() -> None:
    assert is_out_of_city(12.0) is False
    assert is_out_of_city(55.0) is True

    name, lat, lng = resolve_city_centroid("Atlantis")
    assert name == "Atlantis"
    assert (lat, lng) == CITY_CENTROIDS[DEFAULT_FALLBACK_CITY]

    name2, lat2, lng2 = resolve_city_centroid("bengaluru")
    assert name2 == "Bengaluru"
    assert (lat2, lng2) == CITY_CENTROIDS["Bengaluru"]


def test_haversine_zero_and_symmetry() -> None:
    b_lat, b_lng = CITY_CENTROIDS["Bengaluru"]
    m_lat, m_lng = CITY_CENTROIDS["Mumbai"]
    assert haversine_km(b_lat, b_lng, b_lat, b_lng) == 0.0
    d1 = haversine_km(b_lat, b_lng, m_lat, m_lng)
    d2 = haversine_km(m_lat, m_lng, b_lat, b_lng)
    assert abs(d1 - d2) < 1e-9
    assert 800.0 < d1 < 900.0


def test_nearby_bengaluru_restaurant_under_30_minutes() -> None:
    b_lat, b_lng = CITY_CENTROIDS["Bengaluru"]
    restaurants = json.loads(RESTAURANTS_JSON.read_text(encoding="utf-8"))
    blr = [r for r in restaurants if r["city"] == "Bengaluru"]
    distances = [haversine_km(b_lat, b_lng, r["lat"], r["lng"]) for r in blr]
    assert min(travel_minutes(d) for d in distances) <= 10
    assert search_eta_minutes([12], min(distances)) < 30
