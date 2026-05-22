"""Chat 接口 — V2.0.3 intake routing + Mem0 memory + safe dispatch。"""

from fastapi import APIRouter
from app.schemas.chat import ChatRequest, ChatResponse
from app.agent.airline_runtime import AirlineCustomerServiceRuntime

router = APIRouter()

_runtime = AirlineCustomerServiceRuntime()


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """V2.0.3 chat — memory → 归一化 → 路由 → 分发 → 回答 → store_memory。"""
    result = await _runtime.handle_message(
        req.message,
        session_state={"session_id": req.session_id, "user_id": req.user_id},
    )
    return ChatResponse(
        answer=result["answer"],
        session_id=result["session_id"],
        route=result.get("route", "scenario_agent"),
        scenario=result.get("scenario", "general_query"),
        workflow=result.get("workflow", "order_flight"),
        intent_level=result.get("intent_level", "query_only"),
        resolved_order_id=result.get("resolved_order_id"),
        policies_used=result.get("policies_used", []),
        tools_executed=result.get("tools_executed", []),
        tools_blocked=result.get("tools_blocked", []),
        pending_action=result.get("pending_action"),
        write_action_executed=result.get("write_action_executed", False),
        session_state_summary=result.get("session_state_summary"),
        needs_clarification=result.get("needs_clarification", False),
        clarification_options=result.get("clarification_options"),
        normalized_input=result.get("normalized_input"),
        intent_route=result.get("intent_route"),
        grounded_state_summary=result.get("grounded_state_summary"),
        # V2.0.3 memory fields
        memory_available=result.get("memory_available", False),
        memory_hits_count=result.get("memory_hits_count", 0),
        memory_used_for_routing=result.get("memory_used_for_routing", False),
        memory_used_for_order_resolution=result.get("memory_used_for_order_resolution", False),
        memory_context=result.get("memory_context"),
        status="ok",
    )
