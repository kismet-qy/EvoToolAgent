"""Redis Session Store — production/Docker and local verification.

Stores session dict as JSON with auto-expiry (TTL).
Key format: session:{session_id}
Unicode Chinese text is preserved via ensure_ascii=False.
Nested dicts (pending_action, dialogue_focus, etc.) survive
round-trip serialization correctly.

Read failures return None silently (never crash /chat).
Set/delete failures are swallowed (best-effort persistence).
"""

import json
import logging

from app.session.base import SessionStore

_logger = logging.getLogger(__name__)


class RedisSessionStore(SessionStore):
    def __init__(self, redis_url: str, ttl_seconds: int = 86400):
        self._redis_url = redis_url
        self._ttl = ttl_seconds
        self._client = None

    async def _ensure_client(self):
        if self._client is None:
            import redis.asyncio as aioredis
            self._client = aioredis.from_url(self._redis_url, decode_responses=True)
        return self._client

    def _key(self, session_id: str) -> str:
        return f"session:{session_id}"

    async def get(self, session_id: str) -> dict | None:
        try:
            client = await self._ensure_client()
            raw = await client.get(self._key(session_id))
            if not raw:
                return None
            return json.loads(raw)
        except json.JSONDecodeError:
            _logger.warning("Redis session %s: corrupt JSON, returning None", session_id)
            return None
        except Exception:
            return None

    async def set(self, session_id: str, data: dict) -> None:
        try:
            client = await self._ensure_client()
            payload = json.dumps(data, ensure_ascii=False, default=str)
            await client.set(self._key(session_id), payload, ex=self._ttl)
        except Exception:
            pass

    async def delete(self, session_id: str) -> None:
        try:
            client = await self._ensure_client()
            await client.delete(self._key(session_id))
        except Exception:
            pass

    async def ttl(self, session_id: str) -> int:
        """Return remaining TTL in seconds, or -1 if key not found / error."""
        try:
            client = await self._ensure_client()
            t = await client.ttl(self._key(session_id))
            return t if t is not None else -1
        except Exception:
            return -1
