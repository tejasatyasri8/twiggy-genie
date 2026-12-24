from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.cart import router as cart_router
from app.api.eval import router as eval_router
from app.api.orders import router as orders_router
from app.api.profile import router as profile_router
from app.api.restaurants import router as restaurants_router
from app.core.config import settings
from app.services.simulator import run_simulator

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(eval_router)
api_router.include_router(profile_router)
api_router.include_router(restaurants_router)
api_router.include_router(cart_router)
api_router.include_router(orders_router)


def create_rest_app(*, enable_simulator: bool = True) -> FastAPI:
    """Create a standalone FastAPI app serving all REST routes, /health, and optional simulator."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop_event = asyncio.Event()
        sim_task: asyncio.Task[None] | None = None
        if enable_simulator:
            sim_task = asyncio.create_task(run_simulator(stop_event))
        try:
            yield
        finally:
            if sim_task is not None:
                stop_event.set()
                sim_task.cancel()
                try:
                    await sim_task
                except asyncio.CancelledError:
                    pass

    app = FastAPI(
        title="Twiggy Genie Commerce API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
