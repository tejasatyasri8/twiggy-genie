from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import TERMINAL_ORDER_STATUSES
from app.core.security import get_current_user, parse_genie_headers
from app.db.models import Order, OrderStatusEvent, User
from app.db.session import AsyncSessionLocal, get_db
from app.schemas.order import (
    CancelOrderResponse,
    OrderDTO,
    OrderListResponse,
    OrderPreviewResponse,
    PlaceOrderRequest,
    PlaceOrderResponse,
)
from app.services import order_events
from app.services.order_service import (
    cancel_order,
    get_order,
    list_orders,
    place_order,
    preview_order,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])

SSE_KEEPALIVE_INTERVAL_SECONDS = 15.0
SSE_DB_POLL_INTERVAL_SECONDS = 2.0


def _format_sse_event(event_name: str, data: dict) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data)}\n\n"


@router.post("/preview", response_model=OrderPreviewResponse)
async def create_order_preview(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    genie_ctx = parse_genie_headers(request)
    res = await preview_order(db, current_user, genie_ctx=genie_ctx)
    if not res.ok:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=res.model_dump(mode="json"),
        )
    return res


@router.post("", response_model=PlaceOrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: PlaceOrderRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    genie_ctx = parse_genie_headers(request)
    res = await place_order(
        db,
        current_user,
        confirmation_id=payload.confirmation_id,
        high_value_confirmed=payload.high_value_confirmed,
        genie_ctx=genie_ctx,
    )
    if not res.ok:
        code = (
            status.HTTP_409_CONFLICT
            if res.error_code
            in {
                "CART_CHANGED",
                "INVALID_OR_EXPIRED_CONFIRMATION",
                "CONFIRMATION_SAME_TURN",
                "HIGH_VALUE_CONFIRMATION_REQUIRED",
                "USER_CONFIRMATION_REQUIRED",
            }
            else status.HTTP_400_BAD_REQUEST
        )
        return JSONResponse(
            status_code=code,
            content=res.model_dump(mode="json"),
        )
    return res


@router.get("", response_model=OrderListResponse)
async def get_user_orders(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderListResponse:
    return await list_orders(db, current_user, limit=limit)


@router.get("/{order_id}", response_model=OrderDTO)
async def get_user_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderDTO:
    order = await get_order(db, current_user, order_id)
    if order is None:
        # Always return 404 (not 403) for foreign or missing orders.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_id}' not found.",
        )
    return order


@router.post("/{order_id}/cancel", response_model=CancelOrderResponse)
async def cancel_user_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    outcome, res = await cancel_order(db, current_user, order_id)
    if outcome == "not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_id}' not found.",
        )
    if outcome == "cannot_cancel":
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=res.model_dump(mode="json"),
        )
    return res


@router.get("/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Ownership check: return 404 (not 403) for foreign or missing orders.
    order = await db.scalar(
        select(Order).where(Order.id == order_id, Order.user_id == current_user.id)
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_id}' not found.",
        )

    queue = order_events.subscribe(order_id)

    async def event_generator():
        sent_statuses: set[tuple[str, str]] = set()
        last_keepalive = time.monotonic()
        try:
            # 1. Replay persisted history on connect.
            async with AsyncSessionLocal() as session:
                events = (
                    await session.execute(
                        select(OrderStatusEvent)
                        .where(OrderStatusEvent.order_id == order_id)
                        .order_by(OrderStatusEvent.created_at.asc())
                    )
                ).scalars().all()
                current_order = await session.get(Order, order_id)

            terminal_seen = False
            for ev in events:
                payload = {
                    "order_id": ev.order_id,
                    "status": ev.status,
                    "message": ev.message,
                    "created_at": ev.created_at.isoformat(),
                }
                key = (ev.status, payload["created_at"])
                sent_statuses.add(key)
                yield _format_sse_event("order_status", payload)
                if ev.status in TERMINAL_ORDER_STATUSES:
                    terminal_seen = True

            if terminal_seen or (
                current_order is not None and current_order.status in TERMINAL_ORDER_STATUSES
            ):
                return

            # 2. Live push + 2s DB poll fallback + 15s keepalive heartbeat.
            while True:
                if await request.is_disconnected():
                    return

                try:
                    live_event = await asyncio.wait_for(
                        queue.get(),
                        timeout=SSE_DB_POLL_INTERVAL_SECONDS,
                    )
                    key = (live_event["status"], live_event.get("created_at", ""))
                    if key not in sent_statuses:
                        sent_statuses.add(key)
                        yield _format_sse_event("order_status", live_event)
                    if live_event["status"] in TERMINAL_ORDER_STATUSES:
                        return
                except asyncio.TimeoutError:
                    # DB poll fallback for multi-worker deployments or missed pushes.
                    async with AsyncSessionLocal() as session:
                        db_events = (
                            await session.execute(
                                select(OrderStatusEvent)
                                .where(OrderStatusEvent.order_id == order_id)
                                .order_by(OrderStatusEvent.created_at.asc())
                            )
                        ).scalars().all()
                        db_order = await session.get(Order, order_id)

                    for ev in db_events:
                        payload = {
                            "order_id": ev.order_id,
                            "status": ev.status,
                            "message": ev.message,
                            "created_at": ev.created_at.isoformat(),
                        }
                        key = (ev.status, payload["created_at"])
                        if key not in sent_statuses:
                            sent_statuses.add(key)
                            yield _format_sse_event("order_status", payload)
                        if ev.status in TERMINAL_ORDER_STATUSES:
                            return

                    if db_order is not None and db_order.status in TERMINAL_ORDER_STATUSES:
                        return

                    now_mono = time.monotonic()
                    if now_mono - last_keepalive >= SSE_KEEPALIVE_INTERVAL_SECONDS:
                        last_keepalive = now_mono
                        yield ": keepalive\n\n"
        finally:
            order_events.unsubscribe(order_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
