from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.restaurant import SafeAlternativeDTO


class CartItemDTO(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    prep_minutes: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]


class CartConflictInfo(BaseModel):
    existing_restaurant_id: str
    existing_restaurant_name: str
    existing_item_count: int
    existing_subtotal: int


class CartResponse(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_is_open: bool | None = None
    items: list[CartItemDTO] = Field(default_factory=list)
    item_count: int = 0
    subtotal: int = 0
    delivery_fee: int = 0
    tax: int = 0
    total: int = 0
    eta_minutes: int | None = None
    exceeds_high_value_threshold: bool = False
    within_default_budget: bool = True


class AddToCartRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)
    replace_cart: bool = Field(default=False)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class CartMutationResponse(BaseModel):
    ok: bool = True
    error_code: str | None = None
    message: str | None = None
    reasons: list[str] = Field(default_factory=list)
    cart: CartResponse | None = None
    conflict: CartConflictInfo | None = None
    alternatives: list[SafeAlternativeDTO] = Field(default_factory=list)
