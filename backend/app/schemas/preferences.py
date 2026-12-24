from __future__ import annotations

from pydantic import BaseModel, Field


class FavoriteRestaurantDTO(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    order_count: int
    last_ordered_at: str


class FavoriteDishDTO(BaseModel):
    dish_id: str
    restaurant_id: str
    restaurant_name: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    order_count: int
    total_quantity: int


class UsualComboDTO(BaseModel):
    restaurant_id: str
    restaurant_name: str
    items: list[FavoriteDishDTO]
    estimated_total: int
    label: str


class PreferencesResponse(BaseModel):
    total_orders: int = 0
    favorite_restaurants: list[FavoriteRestaurantDTO] = Field(default_factory=list)
    favorite_dishes: list[FavoriteDishDTO] = Field(default_factory=list)
    preferred_spice_level: int | None = None
    average_spend: int = 0
    usual_combo: UsualComboDTO | None = None
