"""Chat 接口 — V2.0 scenario-based runtime。兼容旧版 /chat。"""

from fastapi import APIRouter
from app.schemas.chat import ChatRequest, ChatResponse
from app.agent.airline_runtime import AirlineCustomerServiceRuntime

router = APIRouter()

_runtime = AirlineCustomerServiceRuntime()


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """V2.0 chat — 场景规划 + 策略检索 + 工具执行 + 回答生成。"""
    result = await _runtime.handle_message(
        req.message,
        session_state={
            "session_id": req.session_id,
            "user_id": req.user_id,
        },
    )
    return ChatResponse(
        answer=result["answer"],
        session_id=result["session_id"],
        scenario=result.get("scenario", "general_query"),
        workflow=result.get("workflow", "order_flight"),
        intent_level=result.get("intent_level", "query_only"),
        resolved_order_id=result.get("resolved_order_id"),
        policies_used=result.get("policies_used", []),
        tools_executed=result.get("tools_executed", []),
        tools_blocked=result.get("tools_blocked", []),
        pending_action=result.get("pending_action"),
        session_state_summary=result.get("session_state_summary"),
        needs_clarification=result.get("needs_clarification", False),
        clarification_options=result.get("clarification_options"),
        status="ok",
    )
