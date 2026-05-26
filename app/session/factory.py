"""Session store 工厂 — 根据配置返回 Memory 或 Redis store。"""

from app.core.config import settings
from app.session.base import SessionStore
from app.session.memory_store import MemorySessionStore


_store: SessionStore | None = None


def get_session_store() -> SessionStore:
    global _store
    if _store is not None:
        return _store

    if settings.USE_REDIS_SESSION:
        try:
            from app.session.redis_store import RedisSessionStore
            _store = RedisSessionStore(settings.REDIS_URL, ttl_seconds=settings.SESSION_TTL_SECONDS)
            return _store
        except Exception as e:
            if settings.APP_ENV == "docker":
                raise RuntimeError(f"Redis required in docker mode but unavailable: {e}") from e
            # Local fallback
            _store = MemorySessionStore()
            return _store

    _store = MemorySessionStore()
    return _store
