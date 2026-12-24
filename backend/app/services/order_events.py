from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_QUEUE_MAXSIZE = 64

_subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)


def subscribe(order_id: str, maxsize: int = DEFAULT_QUEUE_MAXSIZE) -> asyncio.Queue[dict[str, Any]]:
    """Register an async queue for live updates on `order_id`."""
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=maxsize)
    _subscribers[order_id].add(queue)
    return queue


def unsubscribe(order_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
    """Remove a previously registered subscriber queue safely."""
    subs = _subscribers.get(order_id)
    if not subs:
        return
    subs.discard(queue)
    if not subs:
        _subscribers.pop(order_id, None)


def publish(order_id: str, event_dict: dict[str, Any]) -> None:
    """Non-blocking fan-out to all active subscribers for `order_id`."""
    subs = list(_subscribers.get(order_id, ()))
    for queue in subs:
        try:
            queue.put_nowait(event_dict)
        except asyncio.QueueFull:
            logger.warning(
                "SSE subscriber queue full for order_id=%s; dropping oldest event",
                order_id,
            )
            try:
                _ = queue.get_nowait()
                queue.put_nowait(event_dict)
            except (asyncio.QueueEmpty, asyncio.QueueFull):
                pass
