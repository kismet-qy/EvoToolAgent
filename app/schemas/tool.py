"""工具相关的请求/响应模型。"""
from pydantic import BaseModel


class ToolCallRequest(BaseModel):
    tool_name: str
    tool_args: dict


class ToolCallResponse(BaseModel):
    tool_name: str
    result: dict
    success: bool
