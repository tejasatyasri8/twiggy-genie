from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import (
    ORDER_STATUS_MESSAGES,
    ORDER_STATUS_SEQUENCE,
    TERMINAL_ORDER_STATUSES,
)
from app.db.models import Order, OrderStatusEvent
from app.db.session import AsyncSessionLocal
from app.services import order_events

logger = logging.getLogger(__name__)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def next_order_status(current_status: str) -> str | None:
    """Return the next status in ORDER_STATUS_SEQUENCE, or None if terminal/unknown."""
    if current_status in TERMINAL_ORDER_STATUSES:
        return None
    try:
        idx = ORDER_STATUS_SEQUENCE.index(current_status)
    except ValueError:
        return None
    if idx + 1 >= len(ORDER_STATUS_SEQUENCE):
        return None
    return ORDER_STATUS_SEQUENCE[idx + 1]


def compute_effective_status(
    placed_at: datetime,
    persisted_status: str,
    step_seconds: int | None = None,
    now: datetime | None = None,
) -> str:
    """Compute elapsed-time status on read for non-terminal orders.

    Leaves CANCELLED and DELIVERED untouched so cancelled orders are never resurrected.
    """
    if persisted_status in TERMINAL_ORDER_STATUSES:
        return persisted_status

    step = max(1, step_seconds if step_seconds is not None else settings.simulator_step_seconds)
    current_time = _ensure_utc(now or datetime.now(timezone.utc))
    elapsed = max(0.0, (current_time - _ensure_utc(placed_at)).total_seconds())
    step_index = int(elapsed // step)

    try:
        persisted_idx = ORDER_STATUS_SEQUENCE.index(persisted_status)
    except ValueError:
        return persisted_status

    effective_idx = min(len(ORDER_STATUS_SEQUENCE) - 1, max(persisted_idx, step_index))
    return ORDER_STATUS_SEQUENCE[effective_idx]


async def advance_due_orders(
    *,
    step_seconds: int | None = None,
    db: AsyncSession | None = None,
) -> list[dict[str, str]]:
    """Advance due non-terminal orders using SKIP LOCKED + conditional status UPDATE.

    Commits before publishing events to order_events so SSE consumers always see persisted state.
    """
    step = max(1, step_seconds if step_seconds is not None else settings.simulator_step_seconds)

    if db is not None:
        return await _advance_with_session(db, step)

    async with AsyncSessionLocal() as session:
        return await _advance_with_session(session, step)


async def _advance_with_session(
    session: AsyncSession,
    step: int,
) -> list[dict[str, str]]:
    now = datetime.now(timezone.utc)
    published: list[dict[str, str]] = []

    stmt = (
        select(Order)
        .where(
            Order.status.notin_(TERMINAL_ORDER_STATUSES),
            Order.next_transition_at.is_not(None),
            Order.next_transition_at <= now,
        )
        .with_for_update(skip_locked=True)
        .order_by(Order.next_transition_at.asc())
        .limit(50)
    )
    due_orders = (await session.execute(stmt)).scalars().all()
    if not due_orders:
        return published

    events_to_publish: list[tuple[str, dict[str, str]]] = []
    for order in due_orders:
        nxt = next_order_status(order.status)
        if nxt is None:
            continue
        expected_status = order.status
        next_at = None if nxt in TERMINAL_ORDER_STATUSES else now + timedelta(seconds=step)

        upd = text(
            """
            UPDATE orders
            SET status = :next_status,
                next_transition_at = :next_at,
                updated_at = NOW()
            WHERE id = :order_id
              AND status = :expected_status
            RETURNING id, status
            """
        )
        row = (
            await session.execute(
                upd,
                {
                    "next_status": nxt,
                    "next_at": next_at,
                    "order_id": order.id,
                    "expected_status": expected_status,
                },
            )
        ).first()
        if row is None:
            # Lost race (e.g. cancelled concurrently) — skip cleanly.
            continue

        msg = ORDER_STATUS_MESSAGES.get(nxt, f"Order status updated to {nxt}.")
        event = OrderStatusEvent(
            order_id=order.id,
            status=nxt,
            message=msg,
        )
        session.add(event)
        await session.flush()

        payload = {
            "order_id": order.id,
            "status": nxt,
            "message": msg,
            "created_at": _ensure_utc(event.created_at).isoformat(),
        }
        events_to_publish.append((order.id, payload))

    await session.commit()

    for order_id, payload in events_to_publish:
        order_events.publish(order_id, payload)
        published.append(payload)

    return published


async def run_simulator(
    stop_event: asyncio.Event | None = None,
    *,
    poll_interval_seconds: float = 1.0,
    step_seconds: int | None = None,
) -> None:
    """Background loop advancing due orders until cancelled or stop_event is set."""
    logger.info(
        "Order status simulator started (poll_interval=%.2fs, step_seconds=%s)",
        poll_interval_seconds,
        step_seconds if step_seconds is not None else settings.simulator_step_seconds,
    )
    try:
        while stop_event is None or not stop_event.is_set():
            try:
                await advance_due_orders(step_seconds=step_seconds)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Error while advancing due orders in simulator")
            if stop_event is not None:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=poll_interval_seconds)
                except asyncio.TimeoutError:
                    pass
            else:
                await asyncio.sleep(poll_interval_seconds)
    except asyncio.CancelledError:
        logger.info("Order status simulator cancelled cleanly.")
        raise
