from __future__ import annotations

from pydantic import BaseModel


class TopDishMatchDTO(BaseModel):
    dish_id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    prep_minutes: int
    rating: float
    allergens: list[str]
    safe_for_user: bool
    safety_reasons: list[str]


class DishDTO(BaseModel):
    dish_id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    dish_eta_minutes: int
    safe_for_user: bool
    safety_reasons: list[str]


class RestaurantSummaryDTO(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    price_band: int
    open_hours: str
    is_open: bool
    distance_km: float
    estimated_eta_minutes: int
    out_of_city: bool
    min_dish_price: int
    matching_safe_dish_count: int
    top_matching_dishes: list[TopDishMatchDTO]


class SearchRestaurantsResponse(BaseModel):
    city: str
    count: int
    effective_diet: str
    effective_allergens: list[str]
    restaurants: list[RestaurantSummaryDTO]


class MenuResponse(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    price_band: int
    open_hours: str
    is_open: bool
    distance_km: float
    travel_minutes: int
    out_of_city: bool
    effective_diet: str
    effective_allergens: list[str]
    total_dishes: int
    dishes: list[DishDTO]


class SafeAlternativeDTO(BaseModel):
    dish_id: str
    restaurant_id: str
    restaurant_name: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    prep_minutes: int
    rating: float
    allergens: list[str]
    same_restaurant: bool
