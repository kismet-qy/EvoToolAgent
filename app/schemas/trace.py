"""Trace 相关的响应模型。"""
from pydantic import BaseModel
from datetime import datetime


class TraceStepOut(BaseModel):
    step_index: int
    tool_name: str | None = None
    tool_args: dict | None = None
    tool_result: dict | None = None
    policy_passed: bool | None = None
    policy_reason: str | None = None
    error_message: str | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class TraceOut(BaseModel):
    id: str
    user_input: str
    final_answer: str | None = None
    status: str
    created_at: datetime | None = None
    steps: list[TraceStepOut] = []

    model_config = {"from_attributes": True}
