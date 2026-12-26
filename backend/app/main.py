from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import settings
from app.db.database import engine

from app.api.users import router as users_router
from app.api.conversations import router as conversations_router
from app.api.messages import router as messages_router
from app.api.memories import router as memories_router
from app.api.agent import router as agent_router
from app.api.auth import router as auth_router, eval_router
from app.api.commerce import router as commerce_router
from app.mcp.server import mcp_http_app, mcp_server


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

# CORS: allow the React frontend to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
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
        return {"database": "disconnected"}


app.mount("/", mcp_http_app)
