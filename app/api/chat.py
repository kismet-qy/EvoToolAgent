"""Chat 接口 — V2.0.3.1 session scratchpad + Mem0 memory。"""

from fastapi import APIRouter
from app.schemas.chat import ChatRequest, ChatResponse
from app.agent.airline_runtime import AirlineCustomerServiceRuntime

router = APIRouter()
_runtime = AirlineCustomerServiceRuntime()


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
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
        # V2.0.3.1
        memory_available=result.get("memory_available", False),
        memory_hits_count=result.get("memory_hits_count", 0),
        memory_used_for_routing=result.get("memory_used_for_routing", False),
        memory_used_for_order_resolution=result.get("memory_used_for_order_resolution", False),
        memory_context=result.get("memory_context"),
        session_context_used=result.get("session_context_used", False),
        session_last_order_id=result.get("session_last_order_id"),
        session_last_workflow=result.get("session_last_workflow"),
        session_last_topic=result.get("session_last_topic"),
        last_recommended_seat=result.get("last_recommended_seat"),
        merged_context_summary=result.get("merged_context_summary", ""),
        resolution_source=result.get("resolution_source"),
        mem0_provider_mode=result.get("mem0_provider_mode", "unavailable"),
        mem0_raw_hits_count=result.get("mem0_raw_hits_count", 0),
        mem0_parsed_hits_count=result.get("mem0_parsed_hits_count", 0),
        mem0_last_add_success=result.get("mem0_last_add_success"),
        mem0_last_search_success=result.get("mem0_last_search_success"),
        mem0_last_add_error=result.get("mem0_last_add_error", ""),
        mem0_last_search_error=result.get("mem0_last_search_error", ""),
        confirmation_state=result.get("confirmation_state"),
        pending_action_valid=result.get("pending_action_valid"),
        pending_action_expired=result.get("pending_action_expired"),
        post_write_verification_passed=result.get("post_write_verification_passed"),
        verified_current_seat=result.get("verified_current_seat"),
        expected_target_seat=result.get("expected_target_seat"),
        is_pure_confirmation=result.get("is_pure_confirmation", False),
        confirmation_reason=result.get("confirmation_reason", ""),
        router_branch=result.get("router_branch", ""),
        pending_action_exists=result.get("pending_action_exists", False),
        session_reset_applied=result.get("session_reset_applied", False),
        consistency_rewrite_applied=result.get("consistency_rewrite_applied", False),
        parse_error_type=result.get("parse_error_type"),
        safe_error_response_applied=result.get("safe_error_response_applied", False),
        status="ok",
    )
