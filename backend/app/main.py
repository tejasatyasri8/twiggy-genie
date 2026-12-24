from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route

from app.api.router import api_router
from app.core.config import settings
from app.mcp_server.server import mcp, mcp_asgi_app
from app.services.simulator import run_simulator


def create_app(*, enable_simulator: bool = True) -> FastAPI:
    """Create the combined Twiggy Genie FastAPI app serving REST, exact /mcp, and simulator."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop_event = asyncio.Event()
        sim_task: asyncio.Task[None] | None = None
        async with mcp.session_manager.run():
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

    application = FastAPI(
        title="Twiggy Genie API & MCP Server",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(api_router)

    # Exact-path /mcp ASGI route prevents FastAPI 307 redirects to /mcp/ that drop auth/body.
    application.router.routes.append(
        Route(
            "/mcp",
            endpoint=mcp_asgi_app,
            methods=["GET", "POST", "DELETE", "OPTIONS"],
            include_in_schema=False,
        )
    )

    @application.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
