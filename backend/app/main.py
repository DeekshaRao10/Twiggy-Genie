from fastapi import FastAPI
from sqlalchemy import text

from app.core.config import settings
from app.db.database import engine

from app.api.users import router as users_router
from app.api.conversations import router as conversations_router
from app.api.messages import router as messages_router
from app.api.memories import router as memories_router


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    debug=settings.DEBUG
)


# Register API routers
app.include_router(users_router)
app.include_router(conversations_router)
app.include_router(messages_router)
app.include_router(memories_router)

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

    except Exception as error:
        return {
            "database": "disconnected",
            "error": str(error)
        }