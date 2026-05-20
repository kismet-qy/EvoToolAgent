"""工具的抽象基类和注册表。"""
from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel


class ToolResult(BaseModel):
    """所有工具返回的统一结构。"""
    status: str
    data: dict | None = None
    message: str = ""


class ToolBase(ABC):
    """所有业务工具的基类。"""
    name: str
    description: str

    @abstractmethod
    async def execute(self, db: Any, **kwargs) -> ToolResult:
        ...


# 全局注册表
TOOL_REGISTRY: dict[str, ToolBase] = {}
TOOL_DESCRIPTIONS: dict[str, str] = {}


def register_tool(tool: ToolBase):
    TOOL_REGISTRY[tool.name] = tool
    TOOL_DESCRIPTIONS[tool.name] = tool.description
