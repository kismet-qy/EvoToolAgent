"""Backend infra check script — diagnostic tool, no app server, no eval, no seed.

Usage:
  python scripts/check_backend_infra.py

Exits 0 if all enabled dependencies are healthy, 1 otherwise.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def _mask_url(url: str) -> str:
    if "@" in url:
        parts = url.split("@")
        prefix = parts[0].rsplit(":", 1)[0] + ":***"
        return f"{prefix}@{'@'.join(parts[1:])}"
    return url


def _db_backend_label(db_url: str) -> str:
    if db_url.startswith("sqlite"):
        return "sqlite"
    if "postgresql" in db_url or "asyncpg" in db_url:
        return "postgresql"
    return "unknown"


async def check_db(db_url: str) -> dict:
    from app.storage.database import async_session
    from sqlalchemy import text

    backend = _db_backend_label(db_url)
    try:
        async with async_session() as db:
            await db.execute(text("SELECT 1"))
        return {"status": "ok", "backend": backend, "error": None, "postgresql_active": backend == "postgresql"}
    except Exception as e:
        return {"status": "error", "backend": backend, "error": str(e)[:200], "postgresql_active": backend == "postgresql"}


async def check_redis(redis_url: str, redis_enabled: bool) -> dict:
    if not redis_enabled:
        return {"status": "disabled", "enabled": False, "error": None}
    try:
        import redis.asyncio as aioredis
        client = aioredis.from_url(redis_url, decode_responses=True)
        await client.ping()
        await client.aclose()
        return {"status": "ok", "enabled": True, "error": None}
    except Exception as e:
        return {"status": "error", "enabled": True, "error": str(e)[:200]}


async def run():
    from app.core.config import settings

    print("=== EvoToolAgent Backend Infra Check ===\n")

    db_url = settings.DATABASE_URL
    redis_url = settings.REDIS_URL
    redis_enabled = settings.USE_REDIS_SESSION

    print(f"Database backend: {_db_backend_label(db_url)}")
    print(f"Database URL:    {_mask_url(db_url)}")
    print(f"PostgreSQL mode: {_db_backend_label(db_url) == 'postgresql'}")
    print()

    db_result = await check_db(db_url)
    print(f"DB connection:   {db_result['status']}")
    if db_result["error"]:
        print(f"  Error: {db_result['error']}")

    print()
    print(f"Redis enabled:   {redis_enabled}")
    if redis_enabled:
        print(f"Redis URL:       {redis_url}")

    redis_result = await check_redis(redis_url, redis_enabled)
    print(f"Redis status:    {redis_result['status']}")
    if redis_result["error"]:
        print(f"  Error: {redis_result['error']}")

    print()
    session_backend = "redis" if redis_enabled else "memory"
    print(f"Session backend: {session_backend}")
    print(f"RAG gate:        {'enabled' if settings.RAG_GATED_INTEGRATION_ENABLED else 'disabled'}")
    print(f"Auto seed:       {'enabled' if settings.AUTO_SEED_ON_STARTUP else 'disabled'}")

    # Determine exit code
    errors = []
    if db_result["status"] == "error":
        errors.append("database")
    if redis_enabled and redis_result["status"] == "error":
        errors.append("redis")

    if errors:
        print(f"\nFAIL: {', '.join(errors)} check(s) failed.")
        sys.exit(1)
    else:
        print("\nAll enabled dependencies healthy.")
        sys.exit(0)


if __name__ == "__main__":
    asyncio.run(run())
