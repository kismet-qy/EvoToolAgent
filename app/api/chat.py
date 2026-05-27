"""Chat 接口 — V2.1 JSON-safe error handling + V3.9 SSE streaming。"""

import json
import logging
from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse
from app.schemas.chat import ChatRequest, ChatResponse

logger = logging.getLogger(__name__)


def _format_sse(event: str, data: dict) -> str:
    """Format a single SSE event."""
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {payload}\n\n"

router = APIRouter()

# Lazy init to avoid import-time LLM config error
_runtime = None


def _get_runtime():
    global _runtime
    if _runtime is None:
        from app.agent.airline_runtime import AirlineCustomerServiceRuntime
        _runtime = AirlineCustomerServiceRuntime()
    return _runtime


def _build_safe_response(answer: str, session_id: str = "", status: str = "error") -> dict:
    """Build a minimal, type-safe response dict that always passes Pydantic validation."""
    return {
        "answer": str(answer or ""),
        "session_id": str(session_id or ""),
        "route": "error",
        "scenario": "error",
        "workflow": "unknown",
        "intent_level": "query_only",
        "resolved_order_id": None,
        "policies_used": [],
        "tools_executed": [],
        "tools_blocked": [],
        "pending_action": None,
        "write_action_executed": False,
        "session_state_summary": {},
        "needs_clarification": False,
        "clarification_options": None,
        "normalized_input": {},
        "intent_route": {},
        "grounded_state_summary": {},
        "memory_available": False, "memory_hits_count": 0,
        "memory_used_for_routing": False, "memory_used_for_order_resolution": False,
        "memory_context": {},
        "session_context_used": False,
        "session_last_order_id": None, "session_last_workflow": None,
        "session_last_topic": None, "last_recommended_seat": None,
        "merged_context_summary": "", "resolution_source": None,
        "mem0_provider_mode": "unavailable",
        "mem0_raw_hits_count": 0, "mem0_parsed_hits_count": 0,
        "mem0_last_add_success": None, "mem0_last_search_success": None,
        "mem0_last_add_error": "", "mem0_last_search_error": "",
        "confirmation_state": None, "pending_action_valid": None,
        "pending_action_expired": None,
        "post_write_verification_passed": None,
        "verified_current_seat": None, "expected_target_seat": None,
        "is_pure_confirmation": False, "confirmation_reason": "",
        "router_branch": "error", "pending_action_exists": False,
        "session_reset_applied": False, "session_is_new": False,
        "session_pending_action_exists": False,
        "_diag_received_session_id": "", "_diag_actual_session_id": "",
        "_diag_session_was_found": False,
        "_diag_pending_from_session": False, "_diag_pending_from_result": False,
        "consistency_rewrite_applied": False,
        "parse_error_type": "safe_fallback", "safe_error_response_applied": True,
        "db_reset_applied_this_turn": False,
        "seat_workflow_stage": "none", "current_user_turn": 0,
        "ambiguous_seat_reference": False, "seat_change_requested": False,
        "seat_fee_inquiry": False,
        "trace_id": None, "status": status,
        "shadow_router_enabled": False, "shadow_route": None,
        "shadow_workflow": None, "shadow_confidence": None,
        "shadow_agreement": None, "shadow_mismatch_type": None,
        "shadow_error": None,
        "shadow_enabled_config_value": False, "shadow_timeout_ms_config_value": 0,
        "shadow_disabled_reason": None, "shadow_call_attempted": False,
        "shadow_router_backend": None, "shadow_latency_ms": None,
        "shadow_real_is_write_action": False, "shadow_decision_is_write_action": None,
        "shadow_real_requires_confirmation": False, "shadow_decision_requires_confirmation": None,
        "shadow_real_pending_action_exists": False, "shadow_decision_missing_fields": None,
        "shadow_safety_reason": None, "shadow_compatibility_reason": None,
        "rag_integration_mode": "disabled", "rag_gate_enabled": False,
        "rag_gate_allowed": False, "rag_gate_reason": None,
        "rag_gate_target_flight_no": None, "rag_sources": None,
        "rag_retrieved_chunk_ids": None, "rag_answer_validation": None,
    }


def _sanitize_result(result: dict) -> dict:
    """Ensure all fields expected by ChatResponse exist with safe types."""
    safe = dict(result)
    # Force critical fields to safe types
    safe["answer"] = str(safe.get("answer", ""))
    safe["session_id"] = str(safe.get("session_id", ""))
    safe.setdefault("normalized_input", {})
    safe.setdefault("intent_route", {})
    safe.setdefault("grounded_state_summary", {})
    safe.setdefault("session_state_summary", {})
    safe.setdefault("memory_context", {})
    safe.setdefault("clarification_options", None)
    safe.setdefault("pending_action", None)
    # Ensure lists
    for list_key in ("policies_used", "tools_executed", "tools_blocked"):
        if not isinstance(safe.get(list_key), list):
            safe[list_key] = []
    return safe


@router.post("/chat")
async def chat(req: ChatRequest):
    runtime = _get_runtime()
    session_id = req.session_id or ""

    try:
        result = await runtime.handle_message(
            req.message,
            session_state={"session_id": session_id, "user_id": req.user_id},
        )
    except Exception:
        logger.exception("Unhandled error in /chat handle_message")
        return JSONResponse(
            content=_build_safe_response(
                "抱歉，系统处理请求时遇到内部问题。当前没有执行任何订单或座位变更。",
                session_id),
            status_code=200)

    # Sanitize and build response — nested try to catch Pydantic validation errors
    try:
        safe_result = _sanitize_result(result)
        return ChatResponse(
            answer=safe_result["answer"],
            session_id=safe_result["session_id"],
            route=safe_result.get("route", "scenario_agent"),
            scenario=safe_result.get("scenario", "general_query"),
            workflow=safe_result.get("workflow", "order_flight"),
            intent_level=safe_result.get("intent_level", "query_only"),
            resolved_order_id=safe_result.get("resolved_order_id"),
            policies_used=safe_result.get("policies_used", []),
            tools_executed=safe_result.get("tools_executed", []),
            tools_blocked=safe_result.get("tools_blocked", []),
            pending_action=safe_result.get("pending_action"),
            write_action_executed=safe_result.get("write_action_executed", False),
            session_state_summary=safe_result.get("session_state_summary"),
            needs_clarification=safe_result.get("needs_clarification", False),
            clarification_options=safe_result.get("clarification_options"),
            normalized_input=safe_result.get("normalized_input"),
            intent_route=safe_result.get("intent_route"),
            grounded_state_summary=safe_result.get("grounded_state_summary"),
            memory_available=safe_result.get("memory_available", False),
            memory_hits_count=safe_result.get("memory_hits_count", 0),
            memory_used_for_routing=safe_result.get("memory_used_for_routing", False),
            memory_used_for_order_resolution=safe_result.get("memory_used_for_order_resolution", False),
            memory_context=safe_result.get("memory_context"),
            session_context_used=safe_result.get("session_context_used", False),
            session_last_order_id=safe_result.get("session_last_order_id"),
            session_last_workflow=safe_result.get("session_last_workflow"),
            session_last_topic=safe_result.get("session_last_topic"),
            last_recommended_seat=safe_result.get("last_recommended_seat"),
            merged_context_summary=safe_result.get("merged_context_summary", ""),
            resolution_source=safe_result.get("resolution_source"),
            mem0_provider_mode=safe_result.get("mem0_provider_mode", "unavailable"),
            mem0_raw_hits_count=safe_result.get("mem0_raw_hits_count", 0),
            mem0_parsed_hits_count=safe_result.get("mem0_parsed_hits_count", 0),
            mem0_last_add_success=safe_result.get("mem0_last_add_success"),
            mem0_last_search_success=safe_result.get("mem0_last_search_success"),
            mem0_last_add_error=safe_result.get("mem0_last_add_error", ""),
            mem0_last_search_error=safe_result.get("mem0_last_search_error", ""),
            confirmation_state=safe_result.get("confirmation_state"),
            pending_action_valid=safe_result.get("pending_action_valid"),
            pending_action_expired=safe_result.get("pending_action_expired"),
            post_write_verification_passed=safe_result.get("post_write_verification_passed"),
            verified_current_seat=safe_result.get("verified_current_seat"),
            expected_target_seat=safe_result.get("expected_target_seat"),
            is_pure_confirmation=safe_result.get("is_pure_confirmation", False),
            confirmation_reason=safe_result.get("confirmation_reason", ""),
            router_branch=safe_result.get("router_branch", ""),
            pending_action_exists=safe_result.get("pending_action_exists", False),
            session_reset_applied=safe_result.get("session_reset_applied", False),
            session_is_new=safe_result.get("session_is_new", True),
            session_pending_action_exists=safe_result.get("session_pending_action_exists", False),
            _diag_received_session_id=safe_result.get("_diag_received_session_id", ""),
            _diag_actual_session_id=safe_result.get("_diag_actual_session_id", ""),
            _diag_session_was_found=safe_result.get("_diag_session_was_found", False),
            _diag_pending_from_session=safe_result.get("_diag_pending_from_session", False),
            _diag_pending_from_result=safe_result.get("_diag_pending_from_result", False),
            consistency_rewrite_applied=safe_result.get("consistency_rewrite_applied", False),
            parse_error_type=safe_result.get("parse_error_type"),
            safe_error_response_applied=safe_result.get("safe_error_response_applied", False),
            db_reset_applied_this_turn=safe_result.get("db_reset_applied_this_turn", False),
            seat_workflow_stage=safe_result.get("seat_workflow_stage", "none"),
            current_user_turn=safe_result.get("current_user_turn", 0),
            ambiguous_seat_reference=(safe_result.get("normalized_input") or {}).get("ambiguous_seat_reference", False),
            seat_change_requested=(safe_result.get("normalized_input") or {}).get("seat_change_requested", False),
            seat_fee_inquiry=(safe_result.get("normalized_input") or {}).get("seat_fee_inquiry", False),
            trace_id=safe_result.get("trace_id"),
            status=safe_result.get("status", "ok"),
            # V2.8: Shadow Router diagnostics
            shadow_router_enabled=safe_result.get("shadow_router_enabled", False),
            shadow_route=safe_result.get("shadow_route"),
            shadow_workflow=safe_result.get("shadow_workflow"),
            shadow_confidence=safe_result.get("shadow_confidence"),
            shadow_agreement=safe_result.get("shadow_agreement"),
            shadow_mismatch_type=safe_result.get("shadow_mismatch_type"),
            shadow_error=safe_result.get("shadow_error"),
            # V2.8: Shadow Router diagnostic fields
            shadow_enabled_config_value=safe_result.get("shadow_enabled_config_value", False),
            shadow_timeout_ms_config_value=safe_result.get("shadow_timeout_ms_config_value", 0),
            shadow_disabled_reason=safe_result.get("shadow_disabled_reason"),
            shadow_call_attempted=safe_result.get("shadow_call_attempted", False),
            # V2.8: Shadow Router backend metrics
            shadow_router_backend=safe_result.get("shadow_router_backend"),
            shadow_latency_ms=safe_result.get("shadow_latency_ms"),
            # V2.8: Safety mismatch diagnosis
            shadow_real_is_write_action=safe_result.get("shadow_real_is_write_action", False),
            shadow_decision_is_write_action=safe_result.get("shadow_decision_is_write_action"),
            shadow_real_requires_confirmation=safe_result.get("shadow_real_requires_confirmation", False),
            shadow_decision_requires_confirmation=safe_result.get("shadow_decision_requires_confirmation"),
            shadow_real_pending_action_exists=safe_result.get("shadow_real_pending_action_exists", False),
            shadow_decision_missing_fields=safe_result.get("shadow_decision_missing_fields"),
            shadow_safety_reason=safe_result.get("shadow_safety_reason"),
            shadow_compatibility_reason=safe_result.get("shadow_compatibility_reason"),
            # V2.8: Gated RAG Integration diagnostics
            rag_integration_mode=safe_result.get("rag_integration_mode", "disabled"),
            rag_gate_enabled=safe_result.get("rag_gate_enabled", False),
            rag_gate_allowed=safe_result.get("rag_gate_allowed", False),
            rag_gate_reason=safe_result.get("rag_gate_reason"),
            rag_gate_target_flight_no=safe_result.get("rag_gate_target_flight_no"),
            rag_sources=safe_result.get("rag_sources"),
            rag_retrieved_chunk_ids=safe_result.get("rag_retrieved_chunk_ids"),
            rag_answer_validation=safe_result.get("rag_answer_validation"),
            # V2.10: Order-aware RAG V2 diagnostics
            order_rag_gate_allowed=safe_result.get("order_rag_gate_allowed", False),
            order_rag_gate_reason=safe_result.get("order_rag_gate_reason"),
            order_rag_gate_order_id=safe_result.get("order_rag_gate_order_id"),
            order_rag_gate_knowledge_focus=safe_result.get("order_rag_gate_knowledge_focus"),
            order_rag_resolved_flight_no=safe_result.get("order_rag_resolved_flight_no"),
        )
    except Exception:
        logger.exception("ChatResponse construction failed — returning safe fallback")
        fallback_answer = "抱歉，系统处理请求时遇到内部问题。"
        try:
            fallback_answer = str(result.get("answer", fallback_answer))
        except Exception:
            pass
        return JSONResponse(
            content=_build_safe_response(fallback_answer, session_id),
            status_code=200)


# ═══════════════════════════════════════════════════════════════
# V3.9: SSE Agent Event Streaming
# ═══════════════════════════════════════════════════════════════

@router.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    """SSE Agent Event Streaming endpoint.

    Streams high-level agent events (not token-level LLM output).
    Reuses the existing /chat runtime — no internal changes.

    Events: start, routing, pending, tools, final, done, error
    """
    runtime = _get_runtime()
    session_id = req.session_id or ""

    async def event_generator():
        try:
            # ── start ──
            yield _format_sse("start", {
                "session_id": session_id,
                "message": req.message,
            })

            # ── call runtime ──
            try:
                result = await runtime.handle_message(
                    req.message,
                    session_state={"session_id": session_id, "user_id": req.user_id},
                )
            except Exception:
                logger.exception("Unhandled error in /chat/stream handle_message")
                yield _format_sse("error", {
                    "ok": False,
                    "error": "抱歉，系统处理请求时遇到内部问题。当前没有执行任何订单或座位变更。",
                    "session_id": session_id,
                })
                yield _format_sse("done", {"ok": False})
                return

            # ── routing ──
            yield _format_sse("routing", {
                "route": result.get("route", ""),
                "workflow": result.get("workflow", ""),
                "intent_level": result.get("intent_level", ""),
            })

            # ── pending ──
            if result.get("pending_action"):
                yield _format_sse("pending", {
                    "pending_action": result["pending_action"],
                })

            # ── tools ──
            yield _format_sse("tools", {
                "tools_executed": result.get("tools_executed", []),
                "tools_blocked": result.get("tools_blocked", []),
                "write_action_executed": result.get("write_action_executed", False),
            })

            # ── final ──
            yield _format_sse("final", {
                "answer": result.get("answer", ""),
                "route": result.get("route", ""),
                "workflow": result.get("workflow", ""),
                "intent_level": result.get("intent_level", ""),
                "write_action_executed": result.get("write_action_executed", False),
                "pending_action": result.get("pending_action"),
                "trace_id": result.get("trace_id", ""),
                "session_id": result.get("session_id", session_id),
            })

            yield _format_sse("done", {"ok": True})

        except Exception:
            logger.exception("/chat/stream generator exception")
            yield _format_sse("error", {
                "ok": False,
                "error": "stream internal error",
                "session_id": session_id,
            })
            yield _format_sse("done", {"ok": False})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
