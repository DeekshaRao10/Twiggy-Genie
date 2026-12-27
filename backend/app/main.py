import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import settings
from app.db.database import SessionLocal, engine
from app.services.commerce_service import sync_simulated_order_statuses

from app.api.users import router as users_router
from app.api.conversations import router as conversations_router
from app.api.messages import router as messages_router
from app.api.memories import router as memories_router
from app.api.agent import router as agent_router
from app.api.auth import router as auth_router, eval_router
from app.api.commerce import router as commerce_router
from app.mcp.server import mcp_http_app, mcp_server


logger = logging.getLogger(__name__)


def _run_simulator_tick() -> None:
    db = SessionLocal()
    try:
        sync_simulated_order_statuses(db)
    except Exception:
        db.rollback()
        logger.warning("Order simulator tick failed.", exc_info=True)
    finally:
        db.close()


async def _order_simulator_loop() -> None:
    while True:
        await asyncio.sleep(settings.ORDER_SIMULATOR_POLL_SECONDS)
        await anyio.to_thread.run_sync(_run_simulator_tick)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with mcp_server.session_manager.run():
        simulator_task = asyncio.create_task(_order_simulator_loop())
        try:
            yield
        finally:
            simulator_task.cancel()
            try:
                await simulator_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

# CORS: allow configured frontend origins to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routers
app.include_router(users_router)
app.include_router(conversations_router)
app.include_router(messages_router)
app.include_router(memories_router)
app.include_router(agent_router)
app.include_router(auth_router)
app.include_router(eval_router)
app.include_router(eval_router, prefix="/api")
app.include_router(commerce_router)
app.include_router(commerce_router, prefix="/api")


@app.get("/")
def root():
    return {
        "message": "Welcome to Twiggy Genie!",
        "status": "running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "application": settings.APP_NAME
    }


@app.get("/health/db")
def database_health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {"database": "connected"}

    except Exception:
        return JSONResponse(
            status_code=503,
            content={"database": "disconnected"},
        )


app.mount("/", mcp_http_app)
