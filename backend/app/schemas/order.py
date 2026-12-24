from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.cart import CartItemDTO


class OrderPreviewResponse(BaseModel):
    ok: bool = True
    error_code: str | None = None
    message: str | None = None
    confirmation_id: str | None = None
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    delivery_address: str | None = None
    items: list[CartItemDTO] = Field(default_factory=list)
    subtotal: int = 0
    delivery_fee: int = 0
    tax: int = 0
    total: int = 0
    eta_minutes: int | None = None
    within_default_budget: bool = True
    default_budget: int | None = None
    requires_high_value_confirmation: bool = False
    expires_at: datetime | None = None


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1, max_length=64)
    high_value_confirmed: bool = Field(default=False)


class OrderItemDTO(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderStatusEventDTO(BaseModel):
    status: str
    message: str
    created_at: datetime


class OrderDTO(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    status: str
    persisted_status: str
    delivery_address: str
    subtotal: int
    delivery_fee: int
    tax: int
    total: int
    eta_minutes: int
    placed_at: datetime
    items: list[OrderItemDTO] = Field(default_factory=list)
    status_events: list[OrderStatusEventDTO] = Field(default_factory=list)


class PlaceOrderResponse(BaseModel):
    ok: bool = True
    error_code: str | None = None
    message: str | None = None
    order: OrderDTO | None = None


class OrderListResponse(BaseModel):
    count: int
    orders: list[OrderDTO]


class CancelOrderResponse(BaseModel):
    ok: bool = True
    error_code: str | None = None
    message: str | None = None
    order: OrderDTO | None = None
