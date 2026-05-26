"""Eval session cleanup — clear Redis keys between eval runs.

Only deletes keys matching known eval session prefixes.
Never uses FLUSHDB. No-op when USE_REDIS_SESSION=false.
"""

import logging

_logger = logging.getLogger(__name__)

EVAL_SESSION_PREFIXES = [
    "session:dialogue_",
    "session:dial_",
    "session:sctx_",
    "session:smoke_",
    "session:grag_",
    "session:oar_",
    "session:mcp_eval_",
    "session:redis_check_",
    "session:redis_",
    "session:frontend_demo_",
    "session:shadow_clean_",
    "session:dbg",
    "session:smk",
    "session:dbg2",
    "session:dbg3",
    "session:dbg4",
    "session:dbg5a",
    "session:dbg5b",
    "session:dbg_d005",
    "session:smk_fix",
    "session:smk_fix2",
    "session:smk2",
    "session:smk3",
]


async def clear_eval_sessions() -> int:
    """Delete Redis keys matching eval session prefixes. Returns count deleted."""
    from app.core.config import settings

    if not settings.USE_REDIS_SESSION:
        return 0

    try:
        import redis.asyncio as aioredis
        client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    except Exception:
        return 0

    deleted = 0
    try:
        for prefix in EVAL_SESSION_PREFIXES:
            cursor = 0
            while True:
                cursor, keys = await client.scan(
                    cursor, match=f"{prefix}*", count=100)
                for key in keys:
                    await client.delete(key)
                    deleted += 1
                if cursor == 0:
                    break
    except Exception:
        pass
    finally:
        try:
            await client.aclose()
        except Exception:
            pass

    return deleted
