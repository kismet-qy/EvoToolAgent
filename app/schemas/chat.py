"""Chat 相关的请求/响应模型。"""
from pydantic import BaseModel


class ChatRequest(BaseModel):
    """V2.0.3 chat 请求。"""
    user_id: str = "user_001"
    message: str
    session_id: str | None = None


class ChatResponse(BaseModel):
    """V2.0.3 chat 响应 — 含 memory debug 字段。"""
    answer: str
    session_id: str
    route: str = "scenario_agent"
    scenario: str = "general_query"
    workflow: str = "order_flight"
    intent_level: str = "query_only"
    resolved_order_id: str | None = None
    policies_used: list[str] = []
    tools_executed: list[str] = []
    tools_blocked: list[str] = []
    pending_action: dict | None = None
    write_action_executed: bool = False
    session_state_summary: dict | None = None
    needs_clarification: bool = False
    clarification_options: list[dict] | None = None
    normalized_input: dict | None = None
    intent_route: dict | None = None
    grounded_state_summary: dict | None = None
    # V2.0.3 memory fields
    memory_available: bool = False
    memory_hits_count: int = 0
    memory_used_for_routing: bool = False
    memory_used_for_order_resolution: bool = False
    memory_context: dict | None = None
    trace_id: str | None = None
    status: str = "ok"
