"""内存 Session Store（本地开发/测试用）。"""
import json
from app.session.base import SessionStore


class MemorySessionStore(SessionStore):
    def __init__(self):
        self._store: dict[str, dict] = {}

    async def get(self, session_id: str) -> dict | None:
        raw = self._store.get(session_id)
        return json.loads(json.dumps(raw)) if raw else None  # deep copy

    async def set(self, session_id: str, data: dict) -> None:
        self._store[session_id] = json.loads(json.dumps(data))  # deep copy

    async def delete(self, session_id: str) -> None:
        self._store.pop(session_id, None)
