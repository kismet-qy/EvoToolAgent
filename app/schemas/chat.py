"""Chat 相关的请求/响应模型。"""
from pydantic import BaseModel


class ChatRequest(BaseModel):
    user_id: str
    message: str


class ChatResponse(BaseModel):
    trace_id: str
    answer: str
    status: str
