"""Health check endpoint — DB and Redis connectivity probes."""

from fastapi import APIRouter
from app.core.config import settings
from app.storage.database import async_session
from sqlalchemy import text

router = APIRouter()


def _db_backend_label() -> str:
    url = settings.DATABASE_URL
    if url.startswith("sqlite"):
        return "sqlite"
    if "postgresql" in url or "asyncpg" in url:
        return "postgresql"
    return "unknown"


async def _check_db() -> dict:
    try:
        async with async_session() as db:
            await db.execute(text("SELECT 1"))
        return {"status": "ok", "backend": _db_backend_label(), "error": None}
    except Exception as e:
        return {"status": "error", "backend": _db_backend_label(), "error": str(e)[:200]}


async def _check_redis() -> dict:
    if not settings.USE_REDIS_SESSION:
        return {"status": "disabled", "enabled": False, "error": None}
    try:
        import redis.asyncio as aioredis
        client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await client.ping()
        await client.aclose()
        return {"status": "ok", "enabled": True, "error": None}
    except Exception as e:
        return {"status": "error", "enabled": True, "error": str(e)[:200]}


def _session_backend_label() -> str:
    if settings.USE_REDIS_SESSION:
        return "redis"
    return "memory"


@router.get("/health")
async def health_check():
    db = await _check_db()
    redis = await _check_redis()

    degraded = db["status"] == "error" or redis["status"] == "error"
    overall = "degraded" if degraded else "ok"

    return {
        "status": overall,
        "database": db,
        "redis": redis,
        "session_backend": _session_backend_label(),
        "rag_gate_enabled": settings.RAG_GATED_INTEGRATION_ENABLED,
    }
