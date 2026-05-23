"""Session store 抽象接口。"""
from abc import ABC, abstractmethod


class SessionStore(ABC):
    @abstractmethod
    async def get(self, session_id: str) -> dict | None:
        ...

    @abstractmethod
    async def set(self, session_id: str, data: dict) -> None:
        ...

    @abstractmethod
    async def delete(self, session_id: str) -> None:
        ...
