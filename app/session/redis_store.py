"""Redis Session Store（生产/Docker 环境）。"""
import json
from app.session.base import SessionStore


class RedisSessionStore(SessionStore):
    def __init__(self, redis_url: str):
        self._redis_url = redis_url
        self._client = None

    async def _ensure_client(self):
        if self._client is None:
            import redis.asyncio as aioredis
            self._client = aioredis.from_url(self._redis_url, decode_responses=True)
        return self._client

    async def get(self, session_id: str) -> dict | None:
        try:
            client = await self._ensure_client()
            raw = await client.get(f"session:{session_id}")
            return json.loads(raw) if raw else None
        except Exception:
            return None

    async def set(self, session_id: str, data: dict) -> None:
        try:
            client = await self._ensure_client()
            await client.set(f"session:{session_id}", json.dumps(data, ensure_ascii=False, default=str))
        except Exception:
            pass

    async def delete(self, session_id: str) -> None:
        try:
            client = await self._ensure_client()
            await client.delete(f"session:{session_id}")
        except Exception:
            pass
