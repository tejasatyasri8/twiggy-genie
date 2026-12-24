from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, parse_genie_headers
from app.db.models import User
from app.db.session import get_db
from app.schemas.cart import (
    AddToCartRequest,
    CartMutationResponse,
    CartResponse,
    UpdateCartItemRequest,
)
from app.services.cart_service import (
    add_to_cart,
    clear_cart,
    remove_from_cart,
    update_cart_item,
    view_cart,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


def _error_status(error_code: str | None) -> int:
    if error_code == "DISH_NOT_FOUND":
        return 404
    if error_code == "ITEM_NOT_IN_CART":
        return 404
    if error_code == "CART_CONFLICT":
        return 409
    return 400


@router.get("", response_model=CartResponse)
async def get_cart(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartResponse:
    return await view_cart(db, current_user)


@router.post("/items", response_model=CartMutationResponse)
async def add_cart_item(
    payload: AddToCartRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    genie_ctx = parse_genie_headers(request)
    res = await add_to_cart(
        db,
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        replace_cart=payload.replace_cart,
        session_diet=genie_ctx.session_diet,
        session_allergens=genie_ctx.session_allergens,
    )
    if not res.ok:
        return JSONResponse(
            status_code=_error_status(res.error_code),
            content=res.model_dump(mode="json"),
        )
    return res


@router.patch("/items/{dish_id}", response_model=CartMutationResponse)
async def patch_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    genie_ctx = parse_genie_headers(request)
    res = await update_cart_item(
        db,
        current_user,
        dish_id=dish_id,
        quantity=payload.quantity,
        session_diet=genie_ctx.session_diet,
        session_allergens=genie_ctx.session_allergens,
    )
    if not res.ok:
        return JSONResponse(
            status_code=_error_status(res.error_code),
            content=res.model_dump(mode="json"),
        )
    return res


@router.delete("/items/{dish_id}", response_model=CartMutationResponse)
async def delete_cart_item(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await remove_from_cart(db, current_user, dish_id=dish_id)
    if not res.ok:
        return JSONResponse(
            status_code=_error_status(res.error_code),
            content=res.model_dump(mode="json"),
        )
    return res


@router.delete("", response_model=CartMutationResponse)
async def clear_user_cart(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartMutationResponse:
    return await clear_cart(db, current_user)
