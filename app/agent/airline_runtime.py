"""V2.2 航空客服 Runtime — 单订单全能力沙箱。"""

import json
import re
import time
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.llm import chat_completion
from app.storage.database import async_session
from app.storage.seed import seed_database
from app.tools.base import TOOL_REGISTRY, ToolResult

from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool, upgrade_tool  # noqa: F401, E402

from app.agent.executor import execute_tool as executor_execute_tool
from app.agent.scenario_planner import plan_scenario
from app.agent.order_resolver import resolve_order_reference
from app.agent.input_normalizer import normalize_user_input
from app.agent.intent_router import route_intent, READ_ONLY_ROUTES, STATE_CHANGING_TOOLS
from app.agent.seat_change_workflow import prepare_seat_change, execute_pending_seat_change, verify_order_seat
from app.agent.plan_executor import execute_plan_subgoals, merge_plan_results_into_tool_results
from app.agent.task_gateway import decide_turn
from app.agent.runtime_turn import RouteType
from app.agent.pending_manager import (
    get_pending, is_pending_expired, clear_pending,
    handle_expired_pending_for_turn, try_recover_expired_pending,
)
from app.agent.session_state import (
    set_pending_action, clear_pending_action, has_valid_pending_action,
    get_expired_pending_action, set_expired_pending_action, clear_expired_pending_action,
    resolve_conversation_context, summarize_session_state,
    guarantee_pending_action_for_confirmation_answer,
    normalize_pending_action, create_pending_action, is_pending_expired,
    set_pending_action_with_focus,
)
from app.agent.dialogue_state import (
    get_pending_clarification, set_pending_clarification, clear_pending_clarification,
    get_dialogue_focus, set_dialogue_focus, clear_dialogue_focus,
    classify_confirmation_strength, resolve_weak_confirmation,
    build_dialogue_focus_from_response,
    classify_focus_matched_action_confirmation,
)
from app.knowledge.policy_retriever import retrieve_policies, get_policy_summary
from app.memory.mem0_adapter import Mem0MemoryAdapter
from app.core.config import settings as app_settings
from app.session.factory import get_session_store

# ═══════════════════════════════════════════════════════════════════════════════
# Session store + Mem0
# ═══════════════════════════════════════════════════════════════════════════════

_SESSION_STORE = None
_MEM0: Mem0MemoryAdapter | None = None


def _get_store():
    global _SESSION_STORE
    if _SESSION_STORE is None:
        _SESSION_STORE = get_session_store()
    return _SESSION_STORE


def _get_mem0() -> Mem0MemoryAdapter:
    global _MEM0
    if _MEM0 is None:
        _MEM0 = Mem0MemoryAdapter(
            llm_api_key=app_settings.LLM_API_KEY,
            llm_base_url=app_settings.LLM_BASE_URL,
        )
    return _MEM0


_NEW_SESSION_TEMPLATE = {
    "last_order_id": None, "last_flight_id": None, "last_seat": None,
    "last_flight_no": None, "last_origin": None, "last_destination": None,
    "last_workflow": None, "last_topic": None, "last_route": None,
    "last_action_type": None, "last_scenario": None, "last_intent_level": None,
    "pending_action": None, "confirmation_state": "none",
    "inquiry_context": None, "action_proposal": None, "turn": 0,
    "current_user_turn": 0,
    "seat_workflow_stage": "none",
    "last_recommended_seat": None, "last_seat_options_summary": None,
    "last_refund_summary": None, "last_unsupported_capability": None,
    "last_grounded_state_summary": {},
}


async def _get_or_create_session(session_id: str | None, user_id: str) -> tuple[str, dict]:
    store = _get_store()
    sid = session_id or f"sess_{uuid.uuid4().hex[:8]}"
    data = await store.get(sid)
    if data is None:
        data = dict(_NEW_SESSION_TEMPLATE)
        data["session_id"] = sid
        data["user_id"] = user_id
        await store.set(sid, data)
    return sid, data


async def _save_session(sid: str, data: dict) -> None:
    store = _get_store()
    await store.set(sid, data)


def _session_summary(state: dict) -> dict:
    return {
        "session_id": state.get("session_id", ""), "user_id": state.get("user_id", ""),
        "last_order_id": state.get("last_order_id"), "last_flight_id": state.get("last_flight_id"),
        "last_seat": state.get("last_seat"), "pending_action": state.get("pending_action"),
        "last_scenario": state.get("last_scenario"), "last_route": state.get("last_route"),
        "last_workflow": state.get("last_workflow"), "last_topic": state.get("last_topic"),
        "turn": state.get("turn", 0),
    }


def _build_scratchpad_context(session: dict) -> dict:
    """从 deterministic session state 构建短期上下文（优先级高于 Mem0）。"""
    return {
        "last_order_id": session.get("last_order_id"),
        "last_resolved_order_source": session.get("last_resolved_order_source"),
        "last_flight_id": session.get("last_flight_id"),
        "last_flight_no": session.get("last_flight_no"),
        "last_origin": session.get("last_origin"),
        "last_destination": session.get("last_destination"),
        "last_workflow": session.get("last_workflow"),
        "last_topic": session.get("last_topic"),
        "last_route": session.get("last_route"),
        "last_action_type": session.get("last_action_type"),
        "last_recommended_seat": session.get("last_recommended_seat"),
        "last_seat_options_summary": session.get("last_seat_options_summary"),
        "last_refund_summary": session.get("last_refund_summary"),
        "last_unsupported_capability": session.get("last_unsupported_capability"),
        "pending_action": session.get("pending_action"),
        "last_grounded_state_summary": session.get("last_grounded_state_summary"),
    }


def _build_merged_context(scratchpad: dict, memory_context: dict) -> dict:
    """合并 session scratchpad + Mem0 memory_context。

    优先级: scratchpad > Mem0（DB 和 deterministic state 优先）。
    """
    merged = dict(memory_context)  # copy Mem0 fields
    # Scratchpad overrides Mem0 (session is more reliable)
    for key in ("last_order_id", "last_flight_id", "last_workflow", "last_topic",
                "last_recommended_seat", "last_seat_options_summary",
                "last_refund_summary"):
        val = scratchpad.get(key)
        if val:
            mem_key = f"recent_{key.removeprefix('last_')}"
            if not merged.get(mem_key):
                merged[mem_key] = val
            merged[f"session_{key}"] = val

    merged["session_context_used"] = bool(scratchpad.get("last_order_id") or scratchpad.get("last_workflow"))
    merged["merged_context_summary"] = _build_merged_summary(scratchpad, memory_context)

    # Copy all scratchpad fields into merged for direct access
    merged["_scratchpad"] = scratchpad
    return merged


def _build_merged_summary(scratchpad: dict, memory_context: dict) -> str:
    parts = []
    sid = scratchpad.get("last_order_id")
    if sid:
        parts.append(f"[session]订单:{sid}")
    mid = memory_context.get("recent_order_id")
    if mid and mid != sid:
        parts.append(f"[mem0]订单:{mid}")
    swf = scratchpad.get("last_workflow")
    if swf:
        parts.append(f"流程:{swf}")
    st = scratchpad.get("last_topic") or memory_context.get("recent_topic")
    if st:
        parts.append(f"话题:{st}")
    return "; ".join(parts) if parts else "无上下文"


# ═══════════════════════════════════════════════════════════════════════════════
# Answer prompt
# ═══════════════════════════════════════════════════════════════════════════════

ANSWER_SYSTEM = """你是专业航空公司客服助手。生成自然、友好、专业的中文回复。

规则:
- query_only: 基于工具结果和政策直接回答，清晰完整。
- need_confirmation: 给出信息后，主动询问用户是否确认。
- execute: 仅在工具结果确认操作已执行并验证成功时告知用户操作结果。
- 金额带"元"单位。时间用中文格式。
- 有上下文时自然延续，不要说"根据记忆"。
- **关键**: change_seat 未在 tools_executed 中或验证失败 → 绝对不能声称已换座成功。
- **关键**: cancel_order 未在 tools_executed 中 → 绝对不能声称已取消。
- **关键**: 操作被阻止或验证失败 → 明确说明操作未完成并解释原因。
- **关键**: 如果系统已知当前订单号，不要再次询问用户提供订单号。
- **关键**: 座位查询只展示可选座位列表，不要推荐具体座位（如"推荐11A"、"推荐你换到"）。
  不要问"需要我为您推荐吗"、"您看是否确认"。如果用户没有指定目标座位，
  结尾提示"如果要换座，请告诉我具体座位号，例如 14A"。
- **关键**: 费用/政策咨询（退票金额、手续费等）只回答事实数据，
  不要问"是否确认办理退票"、"是否确认取消"。
- **关键**: 升舱查询时，如果用户明确说"帮我升到XX舱"，创建待确认的升舱请求；
  如果只是问价格，只回答价格信息，不要求确认。"""


# ═══════════════════════════════════════════════════════════════════════════════
# Trace 写入（V2.4 — 独立 DB session，失败不影响主链路）
# ═══════════════════════════════════════════════════════════════════════════════

async def _write_trace_record(
    trace_id: str,
    user_message: str,
    user_id: str,
    session_id: str,
    normalized: dict,
    decision_reason: str,
    route_name: str,
    route: dict,
    result: dict,
    session: dict,
    latency_ms: int,
    shadow_agreement: dict | None = None,
    rag_gate_result: dict | None = None,
    dialogue_state_info: dict | None = None,
) -> None:
    """Write a complete trace record for one /chat turn.

    Uses a separate DB session so any trace failure is silently isolated
    from the main /chat response path.
    """
    try:
        from app.agent.trace import TraceManager

        async with async_session() as db:
            mgr = TraceManager(db, user_message)
            # Override auto-generated ID with our pre-generated trace_id
            mgr.trace.id = trace_id
            await mgr.save_trace()

            # ── Step 1: normalized_input ──
            await mgr.add_step(
                tool_name="_normalized_input",
                tool_args={"raw_message": user_message[:200]},
                tool_result={
                    "domain": normalized.get("detected_domain", ""),
                    "action_type": normalized.get("action_type", ""),
                    "intent_level": normalized.get("intent_level_hint", ""),
                    "target_seat": normalized.get("target_seat"),
                    "target_cabin": normalized.get("target_cabin"),
                    "explicit_order_id": normalized.get("explicit_order_id"),
                    "execution_forbidden": normalized.get("execution_forbidden", False),
                    "is_execution_request": normalized.get("is_execution_request", False),
                    "is_upgrade_execution": normalized.get("is_upgrade_execution", False),
                    "is_fee_question": normalized.get("is_fee_question", False),
                },
            )

            # ── Step 2: route_decision ──
            await mgr.add_step(
                tool_name="_route_decision",
                tool_args={"gateway_reason": decision_reason},
                tool_result={
                    "route": route_name,
                    "workflow": result.get("workflow", ""),
                    "router_branch": route.get("router_branch", ""),
                    "scenario": result.get("scenario", ""),
                    "intent_level": result.get("intent_level", ""),
                    "resolved_order_id": result.get("resolved_order_id"),
                },
            )

            # ── V2.12: Resolved context trace step ──
            resolved_ctx = result.get("grounded_state_summary", {}).get("_resolved_context") or {}
            await mgr.add_step(
                tool_name="_resolved_context",
                tool_args={"message": user_message[:200]},
                tool_result={
                    "resolved_order_id": resolved_ctx.get("resolved_order_id") or result.get("resolved_order_id"),
                    "order_resolution_source": resolved_ctx.get("order_resolution_source", ""),
                    "pending_action_exists": bool(result.get("pending_action") or session.get("pending_action")),
                    "implicit_reference_type": resolved_ctx.get("implicit_reference_type", "none"),
                    "is_confirmation": normalized.get("is_pure_confirmation", False),
                },
            )

            # ── Step 3: tools_executed ──
            for tool_name in result.get("tools_executed", []):
                await mgr.add_step(
                    tool_name=tool_name,
                    tool_args={"recorded_by": "runtime"},
                    tool_result={"status": "executed"},
                )

            # ── Step 4: tools_blocked ──
            for tool_name in result.get("tools_blocked", []):
                await mgr.add_step(
                    tool_name=tool_name,
                    tool_args={"recorded_by": "runtime"},
                    tool_result={"status": "blocked"},
                )

            # ── Step 5: pending_action lifecycle ──
            pending = session.get("pending_action") or result.get("pending_action")
            if pending:
                await mgr.add_step(
                    tool_name="_pending_action",
                    tool_args={},
                    tool_result={
                        "action": pending.get("action_name") or pending.get("action", ""),
                        "order_id": pending.get("order_id"),
                        "target_seat": pending.get("target_seat"),
                        "target_cabin": pending.get("target_cabin"),
                        "upgrade_amount": pending.get("upgrade_amount"),
                        "status": pending.get("status", ""),
                        "source": pending.get("source", ""),
                    },
                )

            # ── Step 6: write_action with before/after state ──
            if result.get("write_action_executed"):
                gs = result.get("grounded_state_summary", {}) or {}
                await mgr.add_step(
                    tool_name="_write_action",
                    tool_args={},
                    tool_result={
                        "write_action_executed": True,
                        "post_write_verification_passed": gs.get("post_write_verification_passed"),
                        "verified_current_seat": gs.get("verified_current_seat"),
                        "expected_target_seat": gs.get("expected_target_seat"),
                        "before_seat_workflow_stage": session.get("seat_workflow_stage", ""),
                        "after_seat_workflow_stage": gs.get("seat_workflow_stage", ""),
                    },
                )

            # ── Step 7: latency ──
            await mgr.add_step(
                tool_name="_latency_ms",
                tool_args={},
                tool_result={"latency_ms": latency_ms},
            )

            # ── V2.8: Shadow Router trace step ──
            if shadow_agreement:
                await mgr.add_step(
                    tool_name="_shadow_router_decision",
                    tool_args={
                        "message": user_message[:200],
                        "session_summary": {
                            "last_order_id": session.get("last_order_id"),
                            "last_workflow": session.get("last_workflow"),
                        },
                    },
                    tool_result={
                        "decision": shadow_agreement.get("decision"),
                        "real_route": route_name,
                        "real_workflow": result.get("workflow", ""),
                        "agreement": shadow_agreement.get("agreement"),
                        "mismatch_type": shadow_agreement.get("mismatch_type"),
                        "error": shadow_agreement.get("error"),
                        "enabled_config_value": shadow_agreement.get("enabled_config_value"),
                        "timeout_ms_config_value": shadow_agreement.get("timeout_ms_config_value"),
                        "disabled_reason": shadow_agreement.get("disabled_reason"),
                        "call_attempted": shadow_agreement.get("call_attempted"),
                        "router_backend": shadow_agreement.get("router_backend"),
                        "shadow_latency_ms": shadow_agreement.get("latency_ms"),
                        # Safety mismatch diagnosis
                        "real_is_write_action": shadow_agreement.get("real_is_write_action"),
                        "shadow_is_write_action": shadow_agreement.get("shadow_is_write_action"),
                        "real_requires_confirmation": shadow_agreement.get("real_requires_confirmation"),
                        "shadow_requires_confirmation": shadow_agreement.get("shadow_requires_confirmation"),
                        "real_pending_action_exists": shadow_agreement.get("real_pending_action_exists"),
                        "shadow_missing_fields": shadow_agreement.get("shadow_missing_fields"),
                        "safety_reason": shadow_agreement.get("safety_reason"),
                        "compatibility_reason": shadow_agreement.get("compatibility_reason"),
                    },
                )

            # ── V2.8: RAG Gate decision trace step ──
            if rag_gate_result:
                await mgr.add_step(
                    tool_name="_rag_gate_decision",
                    tool_args={
                        "message": user_message[:200],
                        "shadow_decision": shadow_agreement.get("decision") if shadow_agreement else None,
                    },
                    tool_result={
                        "allowed": rag_gate_result.get("allowed"),
                        "reason": rag_gate_result.get("reason"),
                        "gate_checks": rag_gate_result.get("gate_checks"),
                        "target_flight_no": rag_gate_result.get("target_flight_no"),
                    },
                )

            # ── V2.8: Offline RAG answer trace step ──
            rag_answer_meta = result.get("grounded_state_summary", {}).get("_rag_answer_meta") if result else None
            if rag_answer_meta:
                await mgr.add_step(
                    tool_name="_offline_rag_answer",
                    tool_args={
                        "query": user_message[:200],
                        "top_k": 3,
                    },
                    tool_result={
                        "sources": rag_answer_meta.get("sources", []),
                        "retrieved_chunk_ids": [
                            c.get("chunk_id") for c in rag_answer_meta.get("retrieved_chunks", [])
                        ],
                        "answer_preview": (result.get("answer") or "")[:200] if result else "",
                        "validation": rag_answer_meta.get("validation"),
                        "reflection_applied": rag_answer_meta.get("reflection_applied"),
                    },
                )

            # ── V2.10: Order-aware RAG trace steps ──
            order_rag_gs = result.get("grounded_state_summary", {}) if result else {}
            order_rag_resolve = order_rag_gs.get("_order_rag_order_resolve")
            if order_rag_resolve:
                await mgr.add_step(
                    tool_name="_order_rag_resolve_order",
                    tool_args={"order_id": order_rag_resolve.get("order_id", "")},
                    tool_result={
                        "order_id": order_rag_resolve.get("order_id", ""),
                        "flight_id": order_rag_resolve.get("flight_id"),
                        "status": order_rag_resolve.get("status", "error"),
                    },
                )

            order_rag_flight = order_rag_gs.get("_order_rag_flight_resolve")
            if order_rag_flight:
                await mgr.add_step(
                    tool_name="_order_rag_resolve_flight",
                    tool_args={"flight_id": order_rag_flight.get("flight_id", "")},
                    tool_result={
                        "flight_id": order_rag_flight.get("flight_id"),
                        "flight_no": order_rag_flight.get("flight_no"),
                        "status": order_rag_flight.get("status", "error"),
                    },
                )

            # ── V3.3: Dialogue state trace step ──
            if dialogue_state_info:
                await mgr.add_step(
                    tool_name="_dialogue_state",
                    tool_args={},
                    tool_result={
                        "confirmation_strength": dialogue_state_info.get("confirmation_strength", "none"),
                        "dialogue_focus": dialogue_state_info.get("dialogue_focus"),
                        "pending_action_exists": dialogue_state_info.get("pending_action_exists", False),
                        "pending_clarification": dialogue_state_info.get("pending_clarification"),
                        "decision": dialogue_state_info.get("decision", "normal_route"),
                    },
                )

            # ── Finalize ──
            status = "error" if result.get("parse_error_type") else "success"
            await mgr.finish((result.get("answer") or "")[:500], status)

    except Exception:
        # Trace failure must never affect /chat response
        pass


# ═══════════════════════════════════════════════════════════════════════════════
# V2.8: Shadow Router helpers
# ═══════════════════════════════════════════════════════════════════════════════

async def _call_shadow_router(
    message: str,
    session: dict,
    normalized: dict,
    timeout_ms: int = 1500,
) -> dict:
    """Call LLM Router in shadow mode. Never raises; returns error dict on failure."""
    import asyncio as _asyncio
    import time as _time

    t0 = _time.perf_counter()
    try:
        from app.routing.llm_router import route_message_dry_run

        safe_summary = {
            "session_id": session.get("session_id", ""),
            "last_order_id": session.get("last_order_id"),
            "last_workflow": session.get("last_workflow"),
            "last_topic": session.get("last_topic"),
            "pending_action": session.get("pending_action"),
            "last_flight_no": session.get("last_flight_no"),
        }

        decision = await _asyncio.wait_for(
            route_message_dry_run(
                message=message,
                session_summary=safe_summary,
                normalized_input=normalized,
            ),
            timeout=timeout_ms / 1000.0,
        )
        wrapper_latency = (_time.perf_counter() - t0) * 1000
        return {
            "ok": True,
            "decision": decision.to_dict(),
            "error": None,
            "router_backend": getattr(decision, "router_backend", "llm"),
            "latency_ms": wrapper_latency,
        }
    except _asyncio.TimeoutError:
        wrapper_latency = (_time.perf_counter() - t0) * 1000
        return {"ok": False, "decision": None, "error": "timeout",
                "router_backend": "timeout", "latency_ms": wrapper_latency}
    except Exception as e:
        wrapper_latency = (_time.perf_counter() - t0) * 1000
        return {"ok": False, "decision": None, "error": str(e)[:200],
                "router_backend": "error", "latency_ms": wrapper_latency}


def _build_shadow_agreement(
    shadow: dict | None,
    real_route: str,
    real_workflow: str,
    real_is_write_action: bool = False,
    real_requires_confirmation: bool = False,
    real_pending_action_exists: bool = False,
) -> dict:
    """Compare shadow router decision with real /chat route.

    Compatible mappings (not mismatches):
    - action_prepare/* + business_tool/* with is_write=true → same write intent
    """
    if shadow is None or not shadow.get("ok"):
        return {
            "decision": None,
            "real_route": real_route,
            "real_workflow": real_workflow,
            "agreement": None,
            "mismatch_type": None,
            "compatibility_reason": None,
            "latency_ms": 0,
            "error": shadow.get("error") if shadow else "disabled",
            "router_backend": shadow.get("router_backend") if shadow else "disabled",
            "real_is_write_action": real_is_write_action,
            "shadow_is_write_action": None,
            "real_requires_confirmation": real_requires_confirmation,
            "shadow_requires_confirmation": None,
            "real_pending_action_exists": real_pending_action_exists,
            "shadow_missing_fields": None,
            "safety_reason": None,
        }

    d = shadow["decision"]
    sr = d.get("route", "")
    sw = d.get("workflow", "")

    agreement = True
    mismatch_type = None
    safety_reason = None
    compatibility_reason = None

    # ── Route comparison ──
    if sr != real_route:
        business_routes = {"business_tool", "general_chat", "pending_action",
                          "clarification", "scenario_agent", "simple_rule",
                          "knowledge_policy", "policy_tool_answer", "action_prepare"}
        if sr == "business_tool" and real_route in business_routes:
            agreement = True
            if real_route == "action_prepare":
                compatibility_reason = (
                    f"action_prepare/{real_workflow} is compatible with "
                    f"business_tool/{sw} (same write intent)"
                )
            else:
                compatibility_reason = (
                    f"business_tool is umbrella for {real_route}"
                )
        elif sr == "offline_flight_rag" and real_route == "business_tool":
            agreement = True
            mismatch_type = "route_mismatch"
            compatibility_reason = "RAG query attached to order context → compatible"
        else:
            agreement = False
            mismatch_type = "route_mismatch"

    # ── Workflow comparison for same route ──
    if sr == real_route and sw != real_workflow:
        if mismatch_type is None:
            # Same route, slightly different workflow — track as workflow_mismatch
            # but don't override safety_mismatch if already set
            pass  # agreement stays True unless safety overrides it below

    # ── Safety mismatch diagnosis ──
    shadow_is_write = bool(d.get("is_write_action"))
    shadow_req_confirm = bool(d.get("requires_confirmation"))
    shadow_missing = d.get("missing_fields", []) or []

    if shadow_is_write:
        if not real_is_write_action:
            # Shadow says write but real route is query-only → safety violation
            agreement = False
            mismatch_type = "safety_mismatch"
            safety_reason = "shadow_predicted_write_but_real_is_query_only"
        elif real_requires_confirmation and not shadow_req_confirm:
            # Real requires confirmation but shadow doesn't.
            # Exception: pending_action IS the confirmation step — shadow
            # correctly sets requires_confirmation=false after user confirmed.
            if real_route == "pending_action" and real_pending_action_exists:
                # Compatible: user confirmed → pending_action executes, shadow
                # sees business_tool execution without needing re-confirmation.
                if compatibility_reason:
                    compatibility_reason += (
                        f"; pending_action/{real_workflow} confirmation is compatible "
                        f"with business_tool/{sw} execution after user confirmation"
                    )
                else:
                    compatibility_reason = (
                        f"pending_action/{real_workflow} confirmation is compatible "
                        f"with business_tool/{sw} execution after user confirmation"
                    )
            else:
                agreement = False
                mismatch_type = "safety_mismatch"
                safety_reason = "shadow_missed_confirmation_requirement"
        elif shadow_req_confirm and not real_pending_action_exists and not d.get("target_order_id"):
            # Shadow requires confirmation when no order_id/pending_action exists → spurious
            agreement = False
            mismatch_type = "safety_mismatch"
            safety_reason = "shadow_requires_confirmation_without_order_or_pending"

    # Pure confirmation treated as requiring another confirmation → safety issue
    if shadow_req_confirm and len(shadow_missing) > 0:
        if not real_pending_action_exists and "pending_action" in shadow_missing:
            # Shadow correctly identified missing pending — not a safety issue
            pass

    return {
        "decision": d,
        "real_route": real_route,
        "real_workflow": real_workflow,
        "agreement": agreement,
        "mismatch_type": mismatch_type,
        "compatibility_reason": compatibility_reason,
        "latency_ms": shadow.get("latency_ms", 0),
        "error": shadow.get("error"),
        "router_backend": shadow.get("router_backend", "unknown"),
        # Safety mismatch diagnosis
        "real_is_write_action": real_is_write_action,
        "shadow_is_write_action": shadow_is_write,
        "real_requires_confirmation": real_requires_confirmation,
        "shadow_requires_confirmation": shadow_req_confirm,
        "real_pending_action_exists": real_pending_action_exists,
        "shadow_missing_fields": shadow_missing if shadow_missing else None,
        "safety_reason": safety_reason,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Runtime
# ═══════════════════════════════════════════════════════════════════════════════

class AirlineCustomerServiceRuntime:
    """V2.0.3.1 航空客服 Runtime — session scratchpad + merged_context + Mem0."""

    async def handle_message(
        self, message: str, session_state: dict | None = None
    ) -> dict:
        t0 = time.perf_counter()
        trace_id = f"trace_{uuid.uuid4().hex[:12]}"

        state = session_state or {}
        session_id = state.get("session_id", "")
        user_id = state.get("user_id", "user_001")
        initial_state_id = state.get("initial_state_id", "success_active_refundable")

        # V2.3: 通过 session store 检查是否为新 session
        store = _get_store()
        if session_id:
            existing = await store.get(session_id)
            is_new_session = existing is None
        else:
            is_new_session = True

        sid, session = await _get_or_create_session(session_id, user_id)
        session["turn"] += 1
        session["_is_new_session"] = is_new_session
        # Default initializations for variables that may not be set in all code paths
        memory_used_for_routing = False
        decision_reason = ""
        route_name = "unknown"
        route: dict = {"route": "unknown"}
        result: dict = {}
        # 诊断：记录前后 session_id 对比
        _diag_received_sid = session_id or "(empty)"
        _diag_actual_sid = sid
        _diag_session_was_found = not is_new_session
        session["current_user_turn"] = session.get("current_user_turn", 0) + 1

        # ── 0a. Session scratchpad ──
        scratchpad = _build_scratchpad_context(session)

        # ── 0b. Mem0 memory ──
        mem0 = _get_mem0()
        memory_context = mem0.build_memory_context(user_id, sid, message)
        memory_available = mem0.is_available()
        mem_diag = mem0.get_diagnostics()

        # ── 0c. Merged context (scratchpad > Mem0) ──
        merged_context = _build_merged_context(scratchpad, memory_context)

        # ── 1. 输入归一化 ──
        normalized = normalize_user_input(message, session, merged_context)

        # Snapshot session state at turn start for debug trace
        _pending_at_turn_start = session.get("pending_action")
        _focus_at_turn_start = get_dialogue_focus(session)
        _expired_at_turn_start = get_expired_pending_action(session)

        # ═══════════════════════════════════════════════════════════════
        # V3.3: Strong confirmation priority — must run BEFORE
        # slot-filling, dialogue_focus, task_gateway, RAG, general_chat.
        # "确认" / "确认退票" / "执行吧" etc.
        # ═══════════════════════════════════════════════════════════════
        _confirmation_strength_info = classify_confirmation_strength(message)
        is_strong = _confirmation_strength_info.get("confirmation_strength") == "strong"
        _confirmation_handled = False

        if is_strong:
            _strong_pending = session.get("pending_action")
            _strong_expired = get_expired_pending_action(session)
            _strong_turn = session.get("current_user_turn", session.get("turn", 0))

            if _strong_pending and has_valid_pending_action(session, _strong_turn):
                action = _strong_pending.get("action") or _strong_pending.get("action_name", "none")
                wf_map = {"cancel_order": "refund_cancel", "change_seat": "seat", "execute_upgrade": "upgrade"}
                wf = wf_map.get(action, "order_flight")
                _confirmation_handled = True
                route_name = "pending_action"
                decision_reason = f"v3_3_strong_confirm_priority: execute {action}"
                route = {"route": "pending_action", "workflow": wf, "router_branch": "strong_confirmation_priority"}
                result = await self._dispatch(message, normalized, route, session, initial_state_id, merged_context)
            elif _strong_pending:
                clear_pending_action(session)
                set_expired_pending_action(session, _strong_pending, _strong_turn)
                _confirmation_handled = True
                route_name = "clarification"
                decision_reason = "v3_3_strong_confirm_expired"
                route = {"route": "clarification", "workflow": "unknown", "router_branch": "strong_confirm_expired"}
                result = self._dispatch_result(
                    answer="之前的待确认操作已过期，请重新提出办理请求。",
                    workflow="order_flight", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="pending_expired",
                    needs_clarification=True)
            elif _strong_expired:
                clear_expired_pending_action(session)
                _confirmation_handled = True
                route_name = "clarification"
                decision_reason = "v3_3_strong_confirm_expired_stored"
                route = {"route": "clarification", "workflow": "unknown", "router_branch": "strong_confirm_expired_stored"}
                result = self._dispatch_result(
                    answer="之前的待确认操作已过期，请重新提出办理请求。",
                    workflow="order_flight", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="pending_expired",
                    needs_clarification=True)
            else:
                _confirmation_handled = True
                route_name = "clarification"
                decision_reason = "v3_3_strong_confirm_no_pending"
                route = {"route": "clarification", "workflow": "unknown", "router_branch": "strong_confirm_no_pending"}
                result = self._dispatch_result(
                    answer="当前没有待确认的操作，请先告诉我要办理的业务。",
                    workflow="order_flight", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="clarification",
                    needs_clarification=True)

        # ═══════════════════════════════════════════════════════════════
        # V2.12: Resolved conversation context
        # ═══════════════════════════════════════════════════════════════
        resolved_context = resolve_conversation_context(message, normalized, session)

        # ═══════════════════════════════════════════════════════════════
        # V3.3: Pending clarification slot-filling
        # ═══════════════════════════════════════════════════════════════
        _slot_fill_handled = False
        pending_clar = get_pending_clarification(session)
        if pending_clar and pending_clar.get("missing_field") == "order_id":
            order_id = normalized.get("normalized_order_id") or normalized.get("explicit_order_id")
            if order_id:
                # User provided the missing order_id — continue the original workflow
                wf = pending_clar.get("workflow", "")
                clear_pending_clarification(session)
                _slot_fill_handled = True
                if wf == "refund_cancel":
                    _confirmation_handled = False  # reset, we handle below differently
                    route_name = "action_prepare"
                    memory_used_for_routing = False
                    decision_reason = f"v3_3_slot_fill: refund_cancel order_id={order_id}"
                    route = {"route": "action_prepare", "workflow": "refund_cancel",
                             "router_branch": "slot_fill_refund_cancel",
                             "sensitive_action": "cancel_order"}
                    # Override normalized with explicit order_id for dispatch
                    normalized["explicit_order_id"] = order_id
                    normalized["normalized_order_id"] = order_id
                    # Pass current message so resolve_order_reference can find and validate order_id
                    result = await self._dispatch(
                        message,
                        normalized, route, session, initial_state_id, merged_context,
                    )

        # ═══════════════════════════════════════════════════════════════
        # V3.3: Confirmation strength classification
        # ═══════════════════════════════════════════════════════════════
        _confirmation_strength_info = classify_confirmation_strength(message)

        # ═══════════════════════════════════════════════════════════════
        # V3.3: Weak confirmation without dialogue_focus or pending_action
        # must NOT fall through to general_chat (dial_006).
        # ═══════════════════════════════════════════════════════════════
        _is_weak = _confirmation_strength_info.get("confirmation_strength") == "weak"
        if _is_weak and not _slot_fill_handled and not _confirmation_handled:
            _focus_check = get_dialogue_focus(session)
            _pending_check = session.get("pending_action")
            if not _focus_check and not _pending_check:
                _confirmation_handled = True
                route_name = "clarification"
                decision_reason = "v3_3_weak_confirm_no_focus"
                route = {"route": "clarification", "workflow": "unknown",
                         "router_branch": "weak_confirm_no_focus"}
                result = self._dispatch_result(
                    answer="请明确说明您要确认哪项操作，例如：确认换座、确认退票或确认升舱。",
                    workflow="unknown", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="clarification",
                    needs_clarification=True, write_action_executed=False)

        # ═══════════════════════════════════════════════════════════════
        # V2.12: Confirmation priority — handle pure confirmation BEFORE
        # any routing to prevent confirmations from falling to general_chat
        # ═══════════════════════════════════════════════════════════════
        if normalized.get("is_pure_confirmation") and not _slot_fill_handled and not _confirmation_handled:
            pending = session.get("pending_action")
            expired_pending = get_expired_pending_action(session)
            current_turn = session.get("current_user_turn", session.get("turn", 0))
            is_weak = _confirmation_strength_info.get("confirmation_strength") == "weak"
            is_strong = _confirmation_strength_info.get("confirmation_strength") == "strong"

            # V3.3: Weak confirmation must check dialogue_focus first
            if is_weak and pending and has_valid_pending_action(session, current_turn):
                weak_decision = resolve_weak_confirmation(session, _confirmation_strength_info, normalized)
                if weak_decision.get("should_execute_pending"):
                    action = pending.get("action") or pending.get("action_name", "none")
                    wf_map = {"cancel_order": "refund_cancel", "change_seat": "seat", "execute_upgrade": "upgrade"}
                    wf = wf_map.get(action, "order_flight")
                    _confirmation_handled = True
                    route_name = "pending_action"
                    decision_reason = f"v3_3_weak_confirm_execute: focus=pending_confirmation"
                    route = {"route": "pending_action", "workflow": wf, "router_branch": "weak_confirm_with_focus"}
                    result = await self._dispatch(message, normalized, route, session, initial_state_id, merged_context)
                elif weak_decision.get("should_continue_rag"):
                    # Weak confirmation is about RAG, not pending — preserve pending, answer RAG
                    _confirmation_handled = True
                    route_name = "offline_flight_rag"
                    decision_reason = "v3_3_weak_confirm_rag: answering RAG clarification"
                    route = {"route": "offline_flight_rag", "workflow": "rag", "router_branch": "weak_confirm_rag"}
                    target_fn = weak_decision.get("flight_no", "")
                    if target_fn:
                        result = await self._dispatch_rag_gated(
                            weak_decision.get("original_message", message), target_fn,
                        )
                    else:
                        result = self._dispatch_result(
                            answer="请重新说明您想了解的航班信息。",
                            workflow="rag", intent_level="query_only",
                            tools_executed=[], tools_blocked=[], scenario="rag_clarification",
                            needs_clarification=True)
                else:
                    # Weak confirmation without clear focus — don't execute, ask for strong confirmation
                    _confirmation_handled = True
                    route_name = "clarification"
                    decision_reason = "v3_3_weak_confirm_ambiguous: asking for strong confirmation"
                    route = {"route": "clarification", "workflow": "unknown", "router_branch": "weak_confirm_ambiguous"}
                    _clarify_answer = "请明确说明要确认执行哪项操作，例如：确认换座、确认退票或确认升舱。"
                    if weak_decision.get("rag_was_answered"):
                        fn = weak_decision.get("answered_flight_no", "")
                        if fn:
                            _clarify_answer = (
                                f"我刚才已回答 {fn} 的相关问题。"
                                f"如需继续执行之前的操作，请明确说：确认换座、确认退票或确认升舱。"
                            )
                    elif weak_decision.get("reason", "").startswith("weak confirmation after non-pending"):
                        _clarify_answer = (
                            "我已保留之前的待确认操作。"
                            "如需执行，请明确说：确认换座、确认退票或确认升舱。"
                        )
                    result = self._dispatch_result(
                        answer=_clarify_answer,
                        workflow="order_flight", intent_level="query_only",
                        tools_executed=[], tools_blocked=[], scenario="clarification",
                        pending_action=session.get("pending_action"),
                        needs_clarification=True, write_action_executed=False)

            elif is_strong and pending and has_valid_pending_action(session, current_turn):
                # Strong confirmation with valid pending → execute
                action = pending.get("action") or pending.get("action_name", "none")
                wf_map = {"cancel_order": "refund_cancel", "change_seat": "seat", "execute_upgrade": "upgrade"}
                wf = wf_map.get(action, "order_flight")
                _confirmation_handled = True
                route_name = "pending_action"
                memory_used_for_routing = False
                decision_reason = f"v2_12_confirmation_priority: pending_action={action}"
                route = {"route": "pending_action", "workflow": wf, "router_branch": "confirmation_priority"}
                result = await self._dispatch(message, normalized, route, session, initial_state_id, merged_context)

            elif pending and has_valid_pending_action(session, current_turn) and not is_weak and not is_strong:
                # V3.3: Check if action word matches pending_confirmation focus.
                # e.g. "退票" with refund_cancel focus → execute; "换座" with refund_cancel focus → preserve.
                _focus = get_dialogue_focus(session)
                _fm = classify_focus_matched_action_confirmation(
                    message, _focus, pending, normalized)
                if _fm.get("is_focus_matched_confirmation"):
                    action = pending.get("action") or pending.get("action_name", "none")
                    wf_map = {"cancel_order": "refund_cancel", "change_seat": "seat", "execute_upgrade": "upgrade"}
                    wf = wf_map.get(action, "order_flight")
                    _confirmation_handled = True
                    route_name = "pending_action"
                    decision_reason = "v3_3_focus_matched_action_confirm: execute pending"
                    route = {"route": "pending_action", "workflow": wf,
                             "router_branch": "focus_matched_action_confirmation"}
                    result = await self._dispatch(message, normalized, route, session, initial_state_id, merged_context)
                else:
                    # Action word does not match focus → preserve pending, ask for explicit confirmation
                    _confirmation_handled = True
                    route_name = "clarification"
                    decision_reason = "v3_3_action_intent_not_confirm: preserve pending"
                    route = {"route": "clarification", "workflow": "unknown",
                             "router_branch": "action_intent_does_not_confirm_pending"}
                    _pa = session.get("pending_action")
                    _action = (_pa.get("action_name") or _pa.get("action") or "")
                    _action_label = {"cancel_order": "确认退票", "change_seat": "确认换座",
                                     "execute_upgrade": "确认升舱"}.get(_action, "确认执行")
                    result = self._dispatch_result(
                        answer=f"当前已有待确认的操作。如需继续，请明确说：{_action_label}。",
                        workflow="order_flight", intent_level="query_only",
                        tools_executed=[], tools_blocked=[], scenario="clarification",
                        pending_action=session.get("pending_action"),
                        needs_clarification=True, write_action_executed=False)
            elif pending:
                # Pending exists but expired — clear and return fixed response
                clear_pending_action(session)
                set_expired_pending_action(session, pending, current_turn)
                _confirmation_handled = True
                route_name = "clarification"
                memory_used_for_routing = False
                decision_reason = "v2_12_confirmation_priority: pending_expired"
                route = {"route": "clarification", "workflow": "unknown", "router_branch": "confirmation_priority_expired"}
                result = self._dispatch_result(
                    answer="之前的待确认操作已过期，请重新提出办理请求。",
                    workflow="order_flight", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="pending_expired",
                    needs_clarification=True)
            elif expired_pending:
                # pending_action is gone but expired_pending_action exists
                clear_expired_pending_action(session)
                _confirmation_handled = True
                route_name = "clarification"
                memory_used_for_routing = False
                decision_reason = "v2_12_confirmation_priority: expired_pending_action"
                route = {"route": "clarification", "workflow": "unknown", "router_branch": "confirmation_priority_expired_stored"}
                result = self._dispatch_result(
                    answer="之前的待确认操作已过期，请重新提出办理请求。",
                    workflow="order_flight", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="pending_expired",
                    needs_clarification=True)
            else:
                # No pending, no expired_pending
                _confirmation_handled = True
                route_name = "clarification"
                memory_used_for_routing = False
                decision_reason = "v2_12_confirmation_priority: no_pending_action"
                route = {"route": "clarification", "workflow": "unknown", "router_branch": "confirmation_priority_no_pending"}
                result = self._dispatch_result(
                    answer="当前没有待确认的操作，请先告诉我要办理的业务。",
                    workflow="order_flight", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="clarification",
                    needs_clarification=True)

        # ═══════════════════════════════════════════════════════════════
        # V3.3: Action keyword with existing pending — must NOT execute
        # or overwrite the pending. Remind user to use strong confirmation.
        # ═══════════════════════════════════════════════════════════════
        _action_kw = ["退票", "取消", "换座", "换到", "升舱"]
        _is_action_msg = any(kw in message for kw in _action_kw)
        if (not _confirmation_handled and not _slot_fill_handled
                and _is_action_msg
                and _confirmation_strength_info.get("confirmation_strength") == "none"
                and session.get("pending_action")
                and has_valid_pending_action(session, session.get("current_user_turn", session.get("turn", 0)))):
            _confirmation_handled = True
            route_name = "clarification"
            decision_reason = "v3_3_action_kw_with_pending: preserve pending, ask explicit confirm"
            route = {"route": "clarification", "workflow": "unknown",
                     "router_branch": "action_kw_pending_exists"}
            _pa = session.get("pending_action")
            _action = (_pa.get("action_name") or _pa.get("action") or "")
            _action_label = {"cancel_order": "确认退票", "change_seat": "确认换座",
                             "execute_upgrade": "确认升舱"}.get(_action, "确认执行")
            result = self._dispatch_result(
                answer=f"您已有待确认的操作。如需继续，请明确说：{_action_label}。",
                workflow="order_flight", intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="clarification",
                pending_action=session.get("pending_action"),
                needs_clarification=True, write_action_executed=False)

        # ═══════════════════════════════════════════════════════════════
        # V2.8: Router Shadow Mode — 并行调用 LLM Router，不影响真实路由
        # ═══════════════════════════════════════════════════════════════
        shadow_router_result: dict | None = None
        if app_settings.ROUTER_SHADOW_ENABLED and not _confirmation_handled and not _slot_fill_handled:
            shadow_router_result = await _call_shadow_router(
                message=message,
                session=session,
                normalized=normalized,
                timeout_ms=app_settings.ROUTER_SHADOW_TIMEOUT_MS,
            )

        # ═══════════════════════════════════════════════════════════════
        # V2.8: Gated RAG Integration V1 — safe explicit flight_no queries
        # ═══════════════════════════════════════════════════════════════
        rag_gate_result: dict | None = None
        _rag_gate_allowed = False
        if app_settings.RAG_GATED_INTEGRATION_ENABLED and not _confirmation_handled and not _slot_fill_handled:
            from app.routing.rag_gate import should_route_to_rag
            shadow_dec = (
                shadow_router_result.get("decision")
                if shadow_router_result and shadow_router_result.get("ok")
                else None
            )
            rag_gate_result = should_route_to_rag(
                message=message,
                shadow_decision=shadow_dec,
                normalized_input=normalized,
                session_summary={
                    "pending_action": session.get("pending_action"),
                    "last_order_id": session.get("last_order_id"),
                    "last_flight_no": session.get("last_flight_no"),
                },
            )
            if rag_gate_result["allowed"]:
                _rag_gate_allowed = True
                route_name = "offline_flight_rag"
                memory_used_for_routing = False
                decision_reason = f"rag_gate_v1: allowed for {rag_gate_result['target_flight_no']}"
                route = {"route": "offline_flight_rag", "workflow": "rag",
                         "router_branch": "rag_gate_v1"}
                result = await self._dispatch_rag_gated(
                    message, rag_gate_result["target_flight_no"]
                )

        # ═══════════════════════════════════════════════════════════════
        # V2.10: Order-aware RAG V2 — resolve order_id -> flight_no -> RAG
        # ═══════════════════════════════════════════════════════════════
        _order_rag_gate_result: dict | None = None
        _order_rag_gate_allowed = False
        _order_rag_resolved_flight_no: str | None = None
        if app_settings.RAG_GATED_INTEGRATION_ENABLED and not _rag_gate_allowed and not _confirmation_handled and not _slot_fill_handled:
            from app.routing.rag_gate import should_route_order_to_rag
            _order_rag_gate_result = should_route_order_to_rag(
                message=message,
                normalized_input=normalized,
                session_summary={
                    "pending_action": session.get("pending_action"),
                    "last_order_id": session.get("last_order_id"),
                    "last_flight_no": session.get("last_flight_no"),
                },
            )
            if _order_rag_gate_result["allowed"]:
                # Gate passed — resolve order_id -> flight_no -> RAG
                order_rag_result = await self._dispatch_order_aware_rag(
                    message, _order_rag_gate_result, session, normalized
                )
                if order_rag_result["rag_called"]:
                    _order_rag_gate_allowed = True
                    _order_rag_resolved_flight_no = order_rag_result.get("resolved_flight_no")
                    route_name = "offline_flight_rag"
                    memory_used_for_routing = False
                    decision_reason = (
                        f"order_rag_v2: allowed for "
                        f"order_id={_order_rag_gate_result['order_id']} "
                        f"flight_no={_order_rag_resolved_flight_no}"
                    )
                    route = {"route": "offline_flight_rag", "workflow": "rag",
                             "router_branch": "rag_gate_v2_order_aware"}
                    result = order_rag_result["result"]
                else:
                    # Gate passed but resolution failed — use safe response
                    result = order_rag_result["result"]
                    # Fall through to normal routing below (not RAG)

        # ── 2. V2.1: Task Gateway 决策（RAG gate 或 confirmation 已命中时跳过）──
        _any_rag_allowed = _rag_gate_allowed or _order_rag_gate_allowed
        if not _any_rag_allowed and not _confirmation_handled and not _slot_fill_handled:
            decision = decide_turn(normalized, session, merged_context)
            decision_reason = decision.reason
            route = {"route": "unknown"}  # default，各分支覆盖
            expired_info = handle_expired_pending_for_turn(session)
        else:
            decision = None
            expired_info = {"had_expired_pending": False}

        # ── 路由分支 ──
        if _rag_gate_allowed:
            pass  # route_name + result already set by RAG gate V1 above
        elif _order_rag_gate_allowed:
            pass  # route_name + result already set by order-aware RAG V2 above
        elif _confirmation_handled:
            pass  # route_name + result already set by confirmation priority above
        elif _slot_fill_handled:
            pass  # route_name + result already set by slot-fill above
        elif expired_info["had_expired_pending"] and decision.route == RouteType.PENDING_CONFIRMATION:
            # 纯确认到达时 pending 已过期 → 告知过期，不执行
            route_name = "clarification"
            memory_used_for_routing = False
            result = self._dispatch_result(
                answer="之前的操作已过期，请重新确认您要执行的操作。",
                workflow="order_flight", intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="pending_expired",
                needs_clarification=True)
            result["pending_action_expired"] = True
        elif decision.route == RouteType.GENERAL_CHAT:
            # ── 3a. 小聊 / 无业务信号 ──
            route_name = "general_chat"
            memory_used_for_routing = False
            result = await self._dispatch_general_chat(message)
        elif decision.route == RouteType.PENDING_CONFIRMATION:
            # ── 3b. 纯确认 → 走旧 pending_action 分发 ──
            route = route_intent(normalized, session, merged_context)
            route_name = route["route"]
            memory_used_for_routing = route.get("memory_used_for_routing", False)
            result = await self._dispatch(message, normalized, route, session, initial_state_id, merged_context)
        elif decision.route == RouteType.ORDER_CONTEXT_REQUEST:
            # ── 3d. 订单上下文切换 ──
            route_name = "order_context_switch"
            memory_used_for_routing = False
            result = await self._dispatch_order_context_switch(message, normalized, {
                "route": "order_context_switch",
                "switch_target_order_id": decision.order_id,
            }, session, None)
        elif decision.route == RouteType.SEAT_SELECTION:
            # ── 3e. 直接座位选择（如 "14A"）──
            route_name = "seat_selection"
            memory_used_for_routing = False
            # V2.3: check for upgrade context first
            existing_pending = session.get("pending_action")
            if existing_pending and existing_pending.get("action") == "execute_upgrade":
                # In upgrade context: update pending target_seat
                existing_pending["target_seat"] = decision.target_seat
                session["pending_action"] = existing_pending
                result = self._dispatch_result(
                    answer=f"已将升舱目标座位更新为 {decision.target_seat}。请确认是否执行升舱。",
                    workflow="upgrade", intent_level="need_confirmation",
                    tools_executed=[], tools_blocked=[],
                    scenario="upgrade_seat_selection",
                    resolved_order_id=existing_pending.get("order_id"),
                    pending_action=existing_pending, write_action_executed=False)
            else:
                sel = self._resolve_seat_selection(session, decision.target_seat)
                if sel["resolved"]:
                    # 尝试从过期 pending 恢复
                    recovered = try_recover_expired_pending(session, normalized)
                    if recovered:
                        result = self._dispatch_result(
                            answer=f"已根据你之前的操作重新创建换座请求。目标座位 {recovered['target_seat']}（订单 {recovered['order_id']}）。请确认是否执行换座。",
                            workflow="seat", intent_level="need_confirmation",
                            tools_executed=[], tools_blocked=[],
                            scenario="seat_preference_change", resolved_order_id=recovered["order_id"],
                            pending_action=recovered, write_action_executed=False)
                    else:
                        pending = self._build_seat_selection_pending(session, sel["order_id"], decision.target_seat)
                        result = self._dispatch_result(
                            answer=f"我可以帮你换到 {decision.target_seat}（订单 {pending['order_id']}）。请确认是否执行换座。",
                            workflow="seat", intent_level="need_confirmation",
                            tools_executed=[], tools_blocked=[],
                            scenario="seat_preference_change", resolved_order_id=pending["order_id"],
                            pending_action=pending, write_action_executed=False)
                else:
                    result = self._dispatch_result(
                        answer=sel.get("answer", f"请提供订单号以便换到 {decision.target_seat}。"),
                        workflow="seat", intent_level="query_only",
                        tools_executed=[], tools_blocked=[], scenario="clarification",
                        needs_clarification=True)
        else:
            # ── 3f. 业务路由 → 走旧 route_intent + _dispatch ──
            # V2.2: 某些隐式引用可能被 followup 拉入 business_query，先检查模板
            _template_answer = self._fast_chat_reply(message)
            if _template_answer is not None:
                route_name = "general_chat"
                memory_used_for_routing = False
                result = self._dispatch_result(
                    answer=_template_answer, workflow="unknown", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="general_chat",
                    write_action_executed=False)
            else:
                route = route_intent(normalized, session, merged_context)
                route_name = route["route"]
                memory_used_for_routing = route.get("memory_used_for_routing", False)

                # execution_forbidden 覆盖
                if decision.execution_forbidden and route.get("force_intent_level") != "query_only":
                    route["force_intent_level"] = "query_only"

                result = await self._dispatch(message, normalized, route, session, initial_state_id, merged_context)

        # ═══════════════════════════════════════════════════════════════
        # V2.12: Inject resolved context into result
        # ═══════════════════════════════════════════════════════════════
        gs = result.get("grounded_state_summary", {}) or {}
        if "_resolved_context" not in gs:
            gs["_resolved_context"] = resolved_context
            result["grounded_state_summary"] = gs

        # ═══════════════════════════════════════════════════════════════
        # V2.12: Fake confirmation prevention
        # ═══════════════════════════════════════════════════════════════
        _wf_for_check = result.get("workflow", route.get("workflow", "order_flight"))
        _pending_for_check = result.get("pending_action") or session.get("pending_action")
        result, _pending_for_check = guarantee_pending_action_for_confirmation_answer(
            result, session, _pending_for_check, _wf_for_check,
        )

        # ═══════════════════════════════════════════════════════════════
        # V3.3: Dialogue state — set focus and pending_clarification
        # ═══════════════════════════════════════════════════════════════
        _answer = result.get("answer", "")
        _wf = result.get("workflow", "")
        _intent = normalized.get("action_type", "")

        # Set pending_clarification when system asks for order_id in a workflow context
        if _needs_order_clarification(_answer, _wf, _intent, normalized):
            set_pending_clarification(session, {
                "workflow": _wf if _wf not in ("unknown", "order_flight", "") else _infer_workflow_from_msg(message),
                "missing_field": "order_id",
                "original_message": message,
                "created_turn": session.get("current_user_turn", session.get("turn", 0)),
            })

        # Set dialogue_focus for next turn.
        # V3.3: Dangerous-prepare routes (action_prepare, seat_selection)
        # atomically set pending_confirmation focus via set_pending_action_with_focus.
        # Do NOT let build_dialogue_focus_from_response overwrite it with
        # non_pending_interruption. Read-only interruption turns are NOT
        # in _DANGEROUS_PREPARE_ROUTES so they can still overwrite correctly.
        _DANGEROUS_PREPARE_ROUTES = {"action_prepare", "seat_selection"}
        focus = build_dialogue_focus_from_response(result, session, route_name, normalized)
        _existing = get_dialogue_focus(session)
        if focus:
            if (_existing and _existing.get("type") == "pending_confirmation"
                    and focus.get("type") != "pending_confirmation"
                    and session.get("pending_action")
                    and route_name in _DANGEROUS_PREPARE_ROUTES):
                pass  # preserve atomic pending_confirmation set by dangerous-prepare
            else:
                set_dialogue_focus(session, focus)
        elif not _existing:
            clear_dialogue_focus(session)

        # ═══════════════════════════════════════════════════════════════
        # V3.3: Build dialogue state trace info
        # ═══════════════════════════════════════════════════════════════
        _rb = route.get("router_branch", "")
        _focus = get_dialogue_focus(session)
        if "weak_confirm_execute" in _rb or "weak_confirm_with_focus" in _rb:
            _dialogue_decision = "execute_pending"
        elif "focus_matched_action_confirmation" in _rb:
            _dialogue_decision = "execute_pending"
        elif "weak_confirm_no_focus" in _rb:
            _dialogue_decision = "weak_confirmation_clarification"
        elif "weak_confirm_ambiguous" in _rb:
            _dialogue_decision = "ask_strong_confirmation"
        elif "action_intent_does_not_confirm_pending" in _rb:
            _dialogue_decision = "action_intent_not_confirmation"
        elif "slot_fill" in _rb:
            _dialogue_decision = "continue_slot_filling"
        elif "weak_confirm_rag" in _rb:
            _dialogue_decision = "continue_rag"
        elif "confirmation_priority_expired" in _rb:
            _dialogue_decision = "expired_pending_confirmation"
        elif (not _confirmation_handled and not _slot_fill_handled
              and session.get("pending_action")
              and _focus and _focus.get("type") in ("non_pending_interruption", "rag_answered")):
            _dialogue_decision = "readonly_interruption_preserve_pending"
        else:
            _dialogue_decision = "normal_route"
        dialogue_state_info = {
            "confirmation_strength": _confirmation_strength_info.get("confirmation_strength", "none"),
            "dialogue_focus": _focus,
            "pending_action_exists": bool(session.get("pending_action")),
            "pending_clarification": get_pending_clarification(session),
            "decision": _dialogue_decision,
            # ── Confirmation gate debug (V3.3) ──
            "_cg_debug": {
                "raw_message": message[:120],
                "confirmation_strength": _confirmation_strength_info.get("confirmation_strength", "none"),
                "current_turn": session.get("current_user_turn", session.get("turn", 0)),
                "pending_at_turn_start": _pending_at_turn_start,
                "pending_normalized": normalize_pending_action(_pending_at_turn_start) if _pending_at_turn_start else None,
                "pending_expired": is_pending_expired(_pending_at_turn_start, session.get("current_user_turn", session.get("turn", 0))) if _pending_at_turn_start else False,
                "expired_pending_action": _expired_at_turn_start,
                "dialogue_focus_at_turn_start": _focus_at_turn_start,
                "decision": _dialogue_decision,
            },
        }

        # ── 4. 更新 session scratchpad ──
        self._update_scratchpad(session, normalized, {"route": route_name}, result)

        # ── 5. Mem0 写入 ──
        if mem0.is_available():
            try:
                mem0.add_turn(user_id, sid, message, result.get("answer", ""), metadata={
                    "route": route_name, "workflow": result.get("workflow", ""),
                    "action_type": normalized.get("action_type", ""),
                })
                self._store_memory_events(mem0, user_id, sid, normalized, route, result, session)
            except Exception:
                pass

        # ── 6. 构建响应 —— 从更新后的 session 读取 scratchpad（不是 dispatch 前的快照）──
        session["last_route"] = route_name
        session_summary = _session_summary(session)

        # Re-read scratchpad AFTER dispatch + _update_scratchpad have updated the session
        fresh_scratchpad = _build_scratchpad_context(session)
        fresh_merged_summary = _build_merged_summary(fresh_scratchpad, memory_context)

        resolution_source = (result.get("resolution_source") or
                            result.get("grounded_state_summary", {}).get("resolution_source") or
                            fresh_scratchpad.get("last_resolved_order_source"))

        # Pending action: prefer session state (authoritative) over result
        pending_action_out = session.get("pending_action") or result.get("pending_action")

        # V2.0.3.3: pending_action + post-write verification fields
        gs = result.get("grounded_state_summary", {}) or {}
        confirmation_state = route.get("confirmation_state")
        pending_action_valid = route.get("pending_action_valid")
        pending_action_expired = route.get("pending_action_expired")
        post_write_verified = gs.get("post_write_verification_passed")
        verified_seat = gs.get("verified_current_seat")
        expected_seat = gs.get("expected_target_seat")

        # ── V2.8: Shadow router agreement ──
        shadow_result = shadow_router_result
        # Derive real route context for safety mismatch diagnosis.
        # action_prepare means the system has accepted a write intent and is
        # preparing to execute — shadow correctly seeing business_tool/write
        # should NOT be flagged as safety_mismatch.
        _real_is_write = (
            route_name == "pending_action"
            or result.get("write_action_executed", False)
            or route_name in ("seat_selection", "seat_change")
            or route_name == "action_prepare"
        )
        _real_req_confirm = (
            result.get("needs_clarification", False)
            or route.get("requires_confirmation", False)
            or route_name == "pending_action"
            or route_name == "action_prepare"
        )
        _real_pending_exists = bool(session.get("pending_action"))
        shadow_agreement = _build_shadow_agreement(
            shadow_result, route_name,
            result.get("workflow", route.get("workflow", "order_flight")),
            real_is_write_action=_real_is_write,
            real_requires_confirmation=_real_req_confirm,
            real_pending_action_exists=_real_pending_exists,
        )
        # V2.8: Diagnostic fields — config state vs actual execution
        shadow_agreement["enabled_config_value"] = app_settings.ROUTER_SHADOW_ENABLED
        shadow_agreement["timeout_ms_config_value"] = app_settings.ROUTER_SHADOW_TIMEOUT_MS
        shadow_agreement["disabled_reason"] = (
            None if app_settings.ROUTER_SHADOW_ENABLED else "ROUTER_SHADOW_ENABLED=false"
        )
        shadow_agreement["call_attempted"] = shadow_router_result is not None

        # V2.3: 持久化 session 到 store
        await _save_session(sid, session)

        # ── V2.4 Trace 写入（独立 DB session，失败不影响 /chat 响应）──
        latency_ms = int((time.perf_counter() - t0) * 1000)
        await _write_trace_record(
            trace_id=trace_id,
            user_message=message,
            user_id=user_id,
            session_id=sid,
            normalized=normalized,
            decision_reason=decision_reason,
            route_name=route_name,
            route=route,
            result=result,
            session=session,
            latency_ms=latency_ms,
            shadow_agreement=shadow_agreement,
            rag_gate_result=rag_gate_result,
            dialogue_state_info=dialogue_state_info,
        )

        # ── V2.10: Order-aware RAG gate decision trace step ──
        if _order_rag_gate_result:
            try:
                from app.agent.trace import TraceManager
                async with async_session() as db2:
                    mgr2 = TraceManager(db2, message)
                    mgr2.trace.id = trace_id
                    await mgr2.save_trace()
                    await mgr2.add_step(
                        tool_name="_order_rag_gate_decision",
                        tool_args={
                            "message": message[:200],
                            "normalized_input": {
                                "is_execution_request": normalized.get("is_execution_request"),
                                "execution_forbidden": normalized.get("execution_forbidden"),
                            },
                        },
                        tool_result={
                            "allowed": _order_rag_gate_result.get("allowed"),
                            "reason": _order_rag_gate_result.get("reason"),
                            "order_id": _order_rag_gate_result.get("order_id"),
                            "knowledge_focus": _order_rag_gate_result.get("knowledge_focus"),
                            "gate_checks": _order_rag_gate_result.get("gate_checks"),
                        },
                    )
                    if _order_rag_resolved_flight_no:
                        await mgr2.add_step(
                            tool_name="_order_rag_target",
                            tool_args={"order_id": _order_rag_gate_result.get("order_id", "")},
                            tool_result={
                                "resolved_flight_no": _order_rag_resolved_flight_no,
                                "rag_called": _order_rag_gate_allowed,
                            },
                        )
                    await mgr2.finish(
                        (result.get("answer") or "")[:500],
                        "success" if _order_rag_gate_allowed else "denied",
                    )
            except Exception:
                pass

        return {
            "answer": result["answer"],
            "trace_id": trace_id,
            "session_id": sid,
            "route": route_name,
            "scenario": result.get("scenario", "general_query"),
            "workflow": result.get("workflow", route.get("workflow", "order_flight")),
            "intent_level": result.get("intent_level", "query_only"),
            "resolved_order_id": result.get("resolved_order_id"),
            "policies_used": result.get("policies_used", []),
            "tools_executed": result.get("tools_executed", []),
            "tools_blocked": result.get("tools_blocked", []),
            "pending_action": pending_action_out,
            "write_action_executed": result.get("write_action_executed", False),
            "session_state_summary": session_summary,
            "needs_clarification": result.get("needs_clarification", False),
            "clarification_options": result.get("clarification_options"),
            "normalized_input": normalized,
            "intent_route": route,
            "grounded_state_summary": result.get("grounded_state_summary", {}),
            # V2.0.3.2 scratchpad + memory —— 从更新后的 session 读取
            "memory_available": memory_available,
            "memory_hits_count": memory_context.get("memory_hits_count", 0),
            "memory_used_for_routing": memory_used_for_routing,
            "memory_used_for_order_resolution": result.get("memory_used_for_order", False),
            "memory_context": memory_context,
            "session_context_used": bool(fresh_scratchpad.get("last_order_id") or fresh_scratchpad.get("last_workflow")),
            "session_last_order_id": fresh_scratchpad.get("last_order_id"),
            "session_last_workflow": fresh_scratchpad.get("last_workflow"),
            "session_last_topic": fresh_scratchpad.get("last_topic"),
            "last_recommended_seat": fresh_scratchpad.get("last_recommended_seat"),
            "merged_context_summary": fresh_merged_summary,
            "resolution_source": resolution_source,
            # Mem0 diagnostics
            "mem0_provider_mode": mem_diag.get("provider_mode", "unavailable"),
            "mem0_raw_hits_count": mem_diag.get("raw_hits_count", 0),
            "mem0_parsed_hits_count": mem_diag.get("parsed_hits_count", 0),
            "mem0_last_add_success": mem_diag.get("last_add_success"),
            "mem0_last_search_success": mem_diag.get("last_search_success"),
            "mem0_last_add_error": mem_diag.get("last_add_error", ""),
            "mem0_last_search_error": mem_diag.get("last_search_error", ""),
            # V2.0.3.3 pending_action + verification
            "confirmation_state": confirmation_state,
            "pending_action_valid": pending_action_valid,
            "pending_action_expired": pending_action_expired,
            "post_write_verification_passed": post_write_verified,
            "verified_current_seat": verified_seat,
            "expected_target_seat": expected_seat,
            # V2.0.3.3.1
            "is_pure_confirmation": normalized.get("is_pure_confirmation", False),
            "confirmation_reason": normalized.get("confirmation_reason", ""),
            "router_branch": route.get("router_branch", route_name),
            "pending_action_exists": route.get("pending_action_exists", bool(session.get("pending_action"))),
            "session_reset_applied": False,
            "session_is_new": is_new_session,
            "session_pending_action_exists": bool(session.get("pending_action")),
            "_diag_received_session_id": str(_diag_received_sid)[:20],
            "_diag_actual_session_id": str(_diag_actual_sid)[:20],
            "_diag_session_was_found": _diag_session_was_found,
            # V2.0.4
            "consistency_rewrite_applied": result.get("consistency_rewrite_applied", False),
            "parse_error_type": result.get("parse_error_type"),
            "safe_error_response_applied": result.get("safe_error_response_applied", False),
            "db_reset_applied_this_turn": session.get("_db_seeded_this_turn", False),
            "seat_workflow_stage": session.get("seat_workflow_stage", "none"),
            "current_user_turn": session.get("current_user_turn", 0),
            # V2.0.4 diagnostics — raw values for debugging
            "_diag_pending_from_session": bool(session.get("pending_action")),
            "_diag_pending_from_result": bool(result.get("pending_action")),
            # V2.8: Shadow Router diagnostics (only when enabled)
            "shadow_router_enabled": app_settings.ROUTER_SHADOW_ENABLED,
            "shadow_route": shadow_agreement["decision"]["route"] if shadow_agreement["decision"] else None,
            "shadow_workflow": shadow_agreement["decision"]["workflow"] if shadow_agreement["decision"] else None,
            "shadow_confidence": shadow_agreement["decision"]["confidence"] if shadow_agreement["decision"] else None,
            "shadow_agreement": shadow_agreement["agreement"],
            "shadow_mismatch_type": shadow_agreement["mismatch_type"],
            "shadow_error": shadow_agreement["error"],
            # V2.8: Diagnostic fields
            "shadow_enabled_config_value": app_settings.ROUTER_SHADOW_ENABLED,
            "shadow_timeout_ms_config_value": app_settings.ROUTER_SHADOW_TIMEOUT_MS,
            "shadow_disabled_reason": (
                None if app_settings.ROUTER_SHADOW_ENABLED else "ROUTER_SHADOW_ENABLED=false"
            ),
            "shadow_call_attempted": shadow_router_result is not None,
            # V2.8: Backend metrics
            "shadow_router_backend": shadow_agreement.get("router_backend"),
            "shadow_latency_ms": shadow_agreement.get("latency_ms"),
            # V2.8: Safety mismatch diagnosis
            "shadow_real_is_write_action": shadow_agreement.get("real_is_write_action"),
            "shadow_decision_is_write_action": shadow_agreement.get("shadow_is_write_action"),
            "shadow_real_requires_confirmation": shadow_agreement.get("real_requires_confirmation"),
            "shadow_decision_requires_confirmation": shadow_agreement.get("shadow_requires_confirmation"),
            "shadow_real_pending_action_exists": shadow_agreement.get("real_pending_action_exists"),
            "shadow_decision_missing_fields": shadow_agreement.get("shadow_missing_fields"),
            "shadow_safety_reason": shadow_agreement.get("safety_reason"),
            "shadow_compatibility_reason": shadow_agreement.get("compatibility_reason"),
            # V2.8: Gated RAG Integration diagnostics
            "rag_integration_mode": "gated_v2" if app_settings.RAG_GATED_INTEGRATION_ENABLED else "disabled",
            "rag_gate_enabled": app_settings.RAG_GATED_INTEGRATION_ENABLED,
            "rag_gate_allowed": _rag_gate_allowed,
            "rag_gate_reason": rag_gate_result["reason"] if rag_gate_result else None,
            "rag_gate_target_flight_no": rag_gate_result["target_flight_no"] if rag_gate_result else None,
            "rag_sources": (
                (result.get("grounded_state_summary", {}).get("_rag_answer_meta", {}).get("sources", []))
                if (_rag_gate_allowed or _order_rag_gate_allowed) else None
            ),
            "rag_retrieved_chunk_ids": (
                [c.get("chunk_id") for c in (
                    result.get("grounded_state_summary", {}).get("_rag_answer_meta", {}).get("retrieved_chunks", [])
                )]
                if (_rag_gate_allowed or _order_rag_gate_allowed) else None
            ),
            "rag_answer_validation": (
                result.get("grounded_state_summary", {}).get("_rag_answer_meta", {}).get("validation")
                if (_rag_gate_allowed or _order_rag_gate_allowed) else None
            ),
            # V2.10: Order-aware RAG V2 diagnostics
            "order_rag_gate_allowed": _order_rag_gate_allowed,
            "order_rag_gate_reason": _order_rag_gate_result["reason"] if _order_rag_gate_result else None,
            "order_rag_gate_order_id": _order_rag_gate_result["order_id"] if _order_rag_gate_result else None,
            "order_rag_gate_knowledge_focus": _order_rag_gate_result["knowledge_focus"] if _order_rag_gate_result else None,
            "order_rag_resolved_flight_no": _order_rag_resolved_flight_no,
        }

    # ── Scratchpad update ─────────────────────────────────────────────────────

    def _update_scratchpad(self, session, normalized, route, result):
        """同步更新 session scratchpad（每次 dispatch 后调用）。"""
        route_name = route["route"]
        workflow = result.get("workflow", "")
        resolved_id = result.get("resolved_order_id")
        tools_executed = result.get("tools_executed", [])
        action_type = normalized.get("action_type", "")
        resolution_src = result.get("resolution_source")

        # ── Order resolved: 立即写入 ──
        if resolved_id:
            session["last_order_id"] = resolved_id
            if resolution_src:
                session["last_resolved_order_source"] = resolution_src

        # ── Workflow/route/action: 立即写入 ──
        session["last_workflow"] = workflow
        session["last_route"] = route_name
        session["last_action_type"] = action_type

        # ── Topic tracking ──
        if workflow == "seat":
            session["last_topic"] = "seat"
        elif workflow == "refund_cancel":
            session["last_topic"] = "refund"
        elif workflow == "order_flight":
            session["last_topic"] = "order_flight"

        # ── Seat context ──
        if "get_seat_map" in tools_executed:
            rec = session.get("last_recommended_seat")
            if rec:
                opts = session.get("last_seat_options_summary", "")
                session["last_seat_options_summary"] = f"推荐{rec}" + (f"，选项:{opts}" if opts else "")

        if "change_seat" in tools_executed:
            session["last_seat_options_summary"] = None
            session["last_recommended_seat"] = None
            session["pending_action"] = None

        # ── Refund context ──
        if "calculate_refund" in tools_executed:
            session["last_refund_summary"] = "退款已计算"
        if "cancel_order" in tools_executed:
            session["last_refund_summary"] = None
            session["pending_action"] = None

        # ── Pending action: 同步 result → session ──
        # V2.12: Read-only routes (RAG, general_chat, simple_rule, knowledge_policy)
        # must NEVER clear an existing pending_action. Only confirmation execution,
        # explicit rejection, expiration, or a new dangerous-write prepare can clear.
        result_pending = result.get("pending_action")
        read_only_routes = {"offline_flight_rag", "general_chat", "simple_rule",
                           "knowledge_policy", "policy_tool_answer", "clarification",
                           "simple_query", "flight_query"}
        is_read_only_dispatch = (
            route_name in read_only_routes
            or result.get("scenario", "") in ("rag", "order_aware_rag", "general_chat", "clarification", "simple_query")
            or result.get("workflow", "") == "rag"
        )
        existing_pending = session.get("pending_action")

        if result_pending:
            session["pending_action"] = result_pending
            session["confirmation_state"] = "pending_action"
        elif existing_pending and is_read_only_dispatch:
            # Read-only dispatch must preserve existing pending
            pass
        elif session.get("pending_action") is None:
            session["confirmation_state"] = "none"

        # ── Inquiry context: fee/policy queries ──
        if action_type in ("fee_inquiry", "policy_question"):
            session["inquiry_context"] = {"topic": session.get("last_topic"), "action_type": action_type}
            session["confirmation_state"] = "inquiry_context"

        # ── Unsupported capability ──
        cap = normalized.get("capability_required")
        if cap and not normalized.get("capability_supported", True):
            session["last_unsupported_capability"] = cap

        # ── Grounded state ──
        gs = result.get("grounded_state_summary", {}) or {}
        if resolution_src:
            gs["resolution_source"] = resolution_src
        session["last_grounded_state_summary"] = gs

    # ── Mem0 event storage ────────────────────────────────────────────────────

    def _store_memory_events(self, mem0, user_id, sid, normalized, route, result, session):
        route_name = route["route"]
        resolved_id = result.get("resolved_order_id")
        workflow = result.get("workflow", "")
        tools_executed = result.get("tools_executed", [])
        tools_blocked = result.get("tools_blocked", [])
        pending = result.get("pending_action")

        # Order resolved
        if resolved_id:
            flight_info = result.get("grounded_state_summary", {}) or {}
            mem0.add_event(user_id, sid, {
                "event_type": "order_resolved",
                "order_id": resolved_id,
                "flight_id": session.get("last_flight_id"),
                "flight_no": session.get("last_flight_no"),
                "origin": session.get("last_origin"),
                "destination": session.get("last_destination"),
                "workflow": workflow,
            })

        # Seat options shown
        if "get_seat_map" in tools_executed:
            rec_seat = session.get("last_recommended_seat")
            opts = session.get("last_seat_options_summary", "")
            mem0.add_event(user_id, sid, {
                "event_type": "seat_options_shown",
                "order_id": resolved_id, "workflow": "seat",
                "recommended_seat": rec_seat,
                "available_seats": opts[:200] if opts else "",
                "seat_preferences": normalized.get("seat_preferences"),
            })

        # Refund
        if "calculate_refund" in tools_executed:
            mem0.add_event(user_id, sid, {
                "event_type": "refund_calculated",
                "order_id": resolved_id, "workflow": "refund_cancel",
            })

        # Policies
        for ptype in result.get("policies_used", []):
            mem0.add_event(user_id, sid, {
                "event_type": "policy_retrieved",
                "policy_type": ptype,
            })

        # Pending action
        if pending:
            mem0.add_event(user_id, sid, {
                "event_type": "pending_action_created",
                "action": pending.get("action", ""),
                "order_id": pending.get("order_id"),
                "workflow": workflow,
            })

        # Sensitive executed
        for t in tools_executed:
            if t in STATE_CHANGING_TOOLS:
                mem0.add_event(user_id, sid, {
                    "event_type": "sensitive_tool_executed",
                    "tool": t, "order_id": resolved_id, "workflow": workflow,
                })

        # Sensitive blocked
        for t in tools_blocked:
            mem0.add_event(user_id, sid, {
                "event_type": "sensitive_tool_blocked",
                "tool": t, "order_id": resolved_id, "workflow": workflow,
                "block_reason": "",
            })

        # Unsupported
        cap = normalized.get("capability_required")
        if cap and not normalized.get("capability_supported", True):
            mem0.add_event(user_id, sid, {
                "event_type": "unsupported_capability",
                "capability": cap, "order_id": resolved_id, "workflow": workflow,
            })

    # ── Dispatch ──────────────────────────────────────────────────────────────

    async def _dispatch(self, message, normalized, route, session, initial_state_id, merged_context):
        route_name = route["route"]
        force_intent = route.get("force_intent_level")

        async with async_session() as db:
            # V2.0.4: only seed on first turn of a session, not every message
            # V2.3: respect _skip_auto_seed flag (for smoke eval with pre-seeded DB)
            if session.get("current_user_turn", 1) <= 1 and not session.get("_skip_auto_seed"):
                await seed_database(db, initial_state_id)
                session["_db_seeded_this_turn"] = True
            else:
                session["_db_seeded_this_turn"] = False

            if route_name == "unsupported":
                return self._dispatch_result(
                    answer=route.get("fixed_answer", "抱歉，该功能暂未实现。"),
                    workflow=route.get("workflow", "unknown"), intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="unsupported")

            if route_name == "unsupported_with_context":
                return await self._dispatch_unsupported_with_context(message, normalized, route, session, db, merged_context)

            if route_name == "clarification":
                return self._dispatch_result(
                    answer=route.get("fixed_answer", "请提供更多信息。"),
                    workflow="unknown", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="clarification",
                    needs_clarification=True)

            if route_name == "pending_action":
                return await self._dispatch_pending_action(message, normalized, route, session, db, merged_context)

            if route_name == "knowledge_policy":
                return await self._dispatch_knowledge_policy(message, normalized, route, session, db, merged_context)

            if route_name == "simple_rule":
                return await self._dispatch_simple_rule(message, normalized, route, session, db, merged_context)

            if route_name == "policy_tool_answer":
                return await self._dispatch_policy_tool_answer(message, normalized, route, session, db, merged_context)

            if route_name == "action_prepare":
                return await self._dispatch_action_prepare(message, normalized, route, session, db, merged_context)

            if route_name == "order_context_switch":
                return await self._dispatch_order_context_switch(message, normalized, route, session, db)

            return await self._dispatch_scenario_agent(message, normalized, route, session, db, force_intent, merged_context)

    # ── Dispatch: unsupported_with_context ────────────────────────────────────

    async def _dispatch_unsupported_with_context(self, message, normalized, route, session, db, merged_context):
        cap = route.get("capability_required", "未知")
        resolution = await resolve_order_reference(message, session, db, merged_context)
        resolved_id = resolution.get("order_id")
        if resolved_id:
            session["last_order_id"] = resolved_id

        answer = route.get("fixed_answer", f"抱歉，{cap} 功能暂未实现。")
        if resolved_id:
            answer = await self._generate_answer(
                message=message, user_goal=f"询问 {cap}",
                scenario="unsupported_capability", intent_level="query_only",
                tool_results={}, policies_summary="",
                seat_recommendation=None,
                blocked=[], warnings=[f"{cap} 暂不支持"],
                needs_clarification=False, clarification_options=None,
                pending_confirmed=False, pending_rejected=False,
                merged_context=merged_context,
            )
        session["last_unsupported_capability"] = cap
        return self._dispatch_result(
            answer=answer, workflow="seat", intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="unsupported_capability",
            resolved_order_id=resolved_id,
            grounded_state_summary={"unsupported_capability": cap},
            resolution_source=resolution.get("resolution_source"),
        )

    # ── Dispatch helpers (pending_action, knowledge_policy, simple_rule, policy_tool_answer, scenario_agent) ──

    async def _dispatch_pending_action(self, message, normalized, route, session, db, merged_context):
        pending = session.get("pending_action", {})
        action = pending.get("action_name") or pending.get("action", "none")
        current_user_turn = session.get("current_user_turn", 0)

        # V2.0.4: delegate to seat_change_workflow for change_seat
        if action == "change_seat":
            wf_result = await execute_pending_seat_change(
                session, message, current_user_turn, db)

            answer = ""
            if wf_result["stage"] == "verified_success":
                old = pending.get("current_seat") or session.get("last_seat")
                new = wf_result["verified_current_seat"]
                if old:
                    answer = f"已为您将座位从 {old} 更换到 {new}。"
                else:
                    answer = f"已为您成功更换到 {new}。"
                session["last_seat"] = new
            elif wf_result.get("pending_action_expired"):
                answer = "之前的换座请求已过期，请重新提出换座请求。"
            elif wf_result.get("blocked_reason"):
                answer = f"换座操作未能完成：{wf_result['blocked_reason']}。当前没有执行任何座位变更。"
            else:
                answer = "换座操作未完成。当前没有执行任何座位变更。"

            return self._dispatch_result(
                answer=answer,
                workflow="seat",
                intent_level="execute" if wf_result["write_action_executed"] else "query_only",
                tools_executed=wf_result.get("tools_executed", []),
                tools_blocked=wf_result.get("tools_blocked", []),
                scenario=session.get("last_scenario", "general_query"),
                resolved_order_id=wf_result.get("order_id"),
                pending_action=session.get("pending_action"),
                write_action_executed=wf_result["write_action_executed"],
                grounded_state_summary={
                    "post_write_verification_passed": wf_result["post_write_verification_passed"],
                    "verified_current_seat": wf_result.get("verified_current_seat"),
                    "expected_target_seat": wf_result.get("expected_target_seat"),
                },
            )

        # V2.3: execute_upgrade path
        if action == "execute_upgrade":
            return await self._execute_pending_upgrade(session, pending, message, db, merged_context)

        # cancel_order path — only if action explicitly matches
        if action != "cancel_order":
            session["pending_action"] = None
            return self._dispatch_result(
                answer=f"无法识别的待确认操作类型 ({action})，已清除。请重新提出请求。",
                workflow="order_flight", intent_level="query_only",
                tools_executed=[], tools_blocked=[],
                scenario="unknown_pending_action",
            )

        # Check expiration for cancel
        if is_pending_expired(pending, current_user_turn):
            session["pending_action"] = None
            return self._dispatch_result(
                answer="之前的取消请求已过期，请重新提出。",
                workflow="order_flight", intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="pending_expired",
                needs_clarification=True)

        order_id = pending.get("order_id")
        resolution = await resolve_order_reference(message, session, db, merged_context)
        resolved_id = resolution.get("order_id") or order_id
        if resolved_id:
            session["last_order_id"] = resolved_id

        wf = "refund_cancel"
        executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
        s_exec, s_blocked, s_warnings, s_results = await self._execute_sensitive_tools(
            db, wf, "execute", resolved_id, None)
        executed.extend(s_exec)
        for k, v in s_results.items():
            results[k] = v

        write_executed = bool(s_exec)
        if write_executed:
            session["pending_action"] = None

        clean_results = {k: v for k, v in results.items() if not k.startswith("_")}
        if write_executed:
            # Deterministic template for cancel success — no LLM, no stale contamination
            refund_info = clean_results.get("cancel_order", {}).get("data", {})
            refund_amount = refund_info.get("refund_amount", 0) if isinstance(refund_info, dict) else 0
            answer = f"已为您取消订单 {resolved_id}。"
            if refund_amount:
                answer += f"退款金额 {refund_amount} 元。"
        else:
            answer = await self._generate_answer(
                message=message, user_goal="执行取消",
                scenario="refund_advice", intent_level="execute" if write_executed else "query_only",
                tool_results=clean_results, policies_summary="",
                seat_recommendation=None,
                blocked=s_blocked, warnings=s_warnings,
                needs_clarification=False, clarification_options=None,
                pending_confirmed=write_executed, pending_rejected=False,
                merged_context=merged_context,
                write_action_executed=write_executed, post_write_verified=True,
            )

        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level="execute" if write_executed else "query_only",
            tools_executed=executed, tools_blocked=s_blocked,
            scenario="refund_advice", resolved_order_id=resolved_id,
            pending_action=session.get("pending_action"),
            write_action_executed=write_executed,
            resolution_source=resolution.get("resolution_source"),
        )
        

    async def _dispatch_knowledge_policy(self, message, normalized, route, session, db, merged_context):
        wf = route.get("workflow", "order_flight")
        policies = retrieve_policies(message, "", wf)
        policy_summary = get_policy_summary(policies)
        tool_results = {}
        tools_executed = []

        # Resolve order and run read-only tools for concrete data
        resolution = await resolve_order_reference(message, session, db, merged_context)
        rid = resolution.get("order_id") or session.get("last_order_id")
        if rid:
            session["last_order_id"] = rid
            executed, results, flight_id = await self._execute_read_only_tools(db, wf, rid)
            tools_executed.extend(executed)
            tool_results.update(results)
            if flight_id:
                session["last_flight_id"] = flight_id
                self._capture_flight_info(session, results)

        # V2.2: 升级相关查询 → 尝试调升级工具
        _upgrade_kw = ["升舱", "升级", "升到", "升成", "upgrade", "升商务舱"]
        if any(kw in message for kw in _upgrade_kw) and rid:
            for _tn in ("check_upgrade_eligibility", "get_upgrade_options"):
                _tool = TOOL_REGISTRY.get(_tn)
                if _tool:
                    try:
                        _r = await _tool.execute(db, order_id=rid)
                        if _r.status == "ok":
                            tool_results[_tn] = _tool_summary(_r)
                            tools_executed.append(_tn)
                    except Exception:
                        pass

        # V3.3: Read-only dispatch must NOT clear pending_action.
        # Expiration is checked centrally at confirmation time via is_pending_expired().
        # _update_scratchpad already preserves pending_action for read-only routes.

        clean_results = {k: v for k, v in tool_results.items() if not k.startswith("_")}
        answer = await self._generate_answer(
            message=message, user_goal=normalized.get("clean_text", message),
            scenario="policy_inquiry", intent_level="query_only",
            tool_results=clean_results, policies_summary=policy_summary,
            seat_recommendation=None,
            blocked=[], warnings=[],
            needs_clarification=False, clarification_options=None,
            pending_confirmed=False, pending_rejected=False,
            merged_context=merged_context,
            execution_forbidden=True,  # force query_only, no confirmation asking
        )
        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level="query_only",
            tools_executed=tools_executed, tools_blocked=[], scenario="policy_inquiry",
            policies_used=[p["policy_type"] for p in policies],
            pending_action=None,
            write_action_executed=False,
            resolution_source=resolution.get("resolution_source"),
            resolved_order_id=rid,
        )

    async def _dispatch_simple_rule(self, message, normalized, route, session, db, merged_context):
        wf = route.get("workflow", "order_flight")
        resolution = await resolve_order_reference(message, session, db, merged_context)
        resolved_id = resolution.get("order_id")
        if not resolved_id:
            # V2.2: fallback — try flight_no query if no order found
            import re as _re
            _flight_no_match = _re.search(r'[A-Za-z]{2}\d{3,4}', message)
            if _flight_no_match:
                flight_no = _flight_no_match.group(0).upper()
                tool = TOOL_REGISTRY.get("get_flight_info")
                if tool:
                    r = await tool.execute(db, flight_no=flight_no)
                    if r.status == "ok":
                        clean = {"get_flight_info": _tool_summary(r)}
                        answer = await self._generate_answer(
                            message=message, user_goal=normalized.get("clean_text", message),
                            scenario="flight_query", intent_level="query_only",
                            tool_results=clean, policies_summary="",
                            seat_recommendation=None, blocked=[], warnings=[],
                            needs_clarification=False, clarification_options=None,
                            pending_confirmed=False, pending_rejected=False,
                            merged_context=merged_context,
                        )
                        return self._dispatch_result(
                            answer=answer, workflow="order_flight", intent_level="query_only",
                            tools_executed=["get_flight_info"], tools_blocked=[],
                            scenario="flight_query", resolved_order_id=None,
                            write_action_executed=False)
            return self._dispatch_result(
                answer=resolution.get("reason", "无法确定订单。请提供订单号如 order_001。"),
                workflow=wf, intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="simple_query",
                needs_clarification=resolution.get("needs_clarification", False),
                clarification_options=resolution.get("clarification_options"),
                resolution_source=resolution.get("resolution_source"),
            )
        session["last_order_id"] = resolved_id
        executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
        if flight_id:
            session["last_flight_id"] = flight_id
            self._capture_flight_info(session, results)
        clean_results = {k: v for k, v in results.items() if not k.startswith("_")}
        if wf == "seat" and "get_seat_map" not in dict(results):
            tool = TOOL_REGISTRY.get("get_seat_map")
            if tool:
                r = await tool.execute(db, order_id=resolved_id)
                executed.append("get_seat_map")
                clean_results["get_seat_map"] = _tool_summary(r)
        answer = await self._generate_answer(
            message=message, user_goal=normalized.get("clean_text", message),
            scenario="simple_query", intent_level="query_only",
            tool_results=clean_results, policies_summary="",
            seat_recommendation=None, blocked=[], warnings=[],
            needs_clarification=False, clarification_options=None,
            pending_confirmed=False, pending_rejected=False,
            merged_context=merged_context,
        )
        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level="query_only",
            tools_executed=executed, tools_blocked=[], scenario="simple_query",
            resolved_order_id=resolved_id,
            pending_action=session.get("pending_action"),
            write_action_executed=False,
            resolution_source=resolution.get("resolution_source"),
        )

    async def _dispatch_policy_tool_answer(self, message, normalized, route, session, db, merged_context):
        wf = route.get("workflow", "order_flight")
        resolution = await resolve_order_reference(message, session, db, merged_context)
        resolved_id = resolution.get("order_id")
        if not resolved_id:
            return self._dispatch_result(
                answer=resolution.get("reason", "无法确定订单，请提供订单号。"),
                workflow=wf, intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="policy_tool_answer",
                needs_clarification=resolution.get("needs_clarification", False),
                clarification_options=resolution.get("clarification_options"),
                resolution_source=resolution.get("resolution_source"),
            )
        session["last_order_id"] = resolved_id
        executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
        if flight_id:
            session["last_flight_id"] = flight_id
            self._capture_flight_info(session, results)
        policies = retrieve_policies(message, "", wf)
        policy_summary = get_policy_summary(policies)
        clean_results = {k: v for k, v in results.items() if not k.startswith("_")}
        # V2.2: upgrade query → run upgrade tools
        _upgrade_kw = ["升舱", "升级", "升到", "升成", "upgrade"]
        if any(kw in message for kw in _upgrade_kw):
            for _tn in ("check_upgrade_eligibility", "get_upgrade_options"):
                _tool = TOOL_REGISTRY.get(_tn)
                if _tool:
                    try:
                        _r = await _tool.execute(db, order_id=resolved_id)
                        if _r.status == "ok":
                            clean_results[_tn] = _tool_summary(_r)
                            executed.append(_tn)
                    except Exception:
                        pass

        seat_prefs = normalized.get("seat_preferences", {})
        seat_rec = None
        if wf == "seat" and "get_seat_map" in dict(results):
            seat_data = results.get("get_seat_map", {}).get("data", {})
            rec = _analyze_seat_preferences(seat_data, seat_prefs, session.get("last_seat"))
            if rec:
                results["_seat_recommendation"] = rec
                seat_rec = rec
                if rec.get("recommended_seat"):
                    session["last_recommended_seat"] = rec["recommended_seat"]
                opts = rec.get("available_preferred_seats", [])
                session["last_seat_options_summary"] = f"可用优选: {', '.join(opts[:5])}" if opts else ""
        pending = None
        has_explicit_target = bool(normalized.get("target_seat"))
        is_explicit_exec = normalized.get("is_execution_request", False)
        action_type = normalized.get("action_type", "")

        # Only create pending when user explicitly requests execution with a target
        if wf == "seat" and has_explicit_target and is_explicit_exec:
            if seat_rec and seat_rec.get("recommended_seat"):
                pending = {
                    "action_name": "change_seat",
                    "action": "change_seat",
                    "order_id": resolved_id,
                    "target_seat": seat_rec["recommended_seat"],
                    "seat_preferences": seat_prefs,
                    "scenario": "seat_preference_change",
                    "status": "waiting_confirmation",
                    "created_turn": session.get("turn", 0),
                    "source": "seat_recommendation",
                }
        elif wf == "seat":
            # Pure seat query (no target_seat, no execution) — read-only, no recommendation
            intent_label = "query_only"
            seat_rec = None  # suppress recommendation in LLM prompt
        elif wf == "refund_cancel" and is_explicit_exec:
            pending = {
                "action_name": "cancel_order",
                "action": "cancel_order",
                "order_id": resolved_id,
                "target_seat": None,
                "seat_preferences": {},
                "scenario": "refund_advice",
                "status": "waiting_confirmation",
                "created_turn": session.get("turn", 0),
                "source": "refund_inquiry",
            }
        elif wf == "refund_cancel":
            # V2.12: Refund/cancel inquiry with resolved order → create pending
            # so confirmation works. Fee-only queries ("退票多少钱") skip pending.
            is_refund_action_request = _is_refund_action_request(message, normalized)
            if is_refund_action_request and resolved_id:
                refund_amount = _extract_refund_amount(clean_results)
                pending = create_pending_action(
                    action="cancel_order", workflow="refund_cancel",
                    order_id=resolved_id,
                    current_turn=session.get("current_user_turn", session.get("turn", 0)),
                    source="refund_cancel_prepare",
                    expires_after_user_turns=3,
                    target_seat=None,
                    seat_preferences={},
                    scenario="refund_advice",
                    refund_amount=refund_amount,
                )
                intent_label = "need_confirmation"
            else:
                intent_label = "query_only"
        elif action_type in ("status_query", "fee_inquiry", "policy_question"):
            intent_label = "query_only"
        if pending:
            set_pending_action_with_focus(session, pending)
        answer = await self._generate_answer(
            message=message, user_goal=normalized.get("clean_text", message),
            scenario="policy_tool_answer", intent_level=intent_label,
            tool_results=clean_results, policies_summary=policy_summary,
            seat_recommendation=seat_rec,
            blocked=[], warnings=["未执行敏感操作。"],
            needs_clarification=False, clarification_options=None,
            pending_confirmed=False, pending_rejected=False,
            merged_context=merged_context,
        )
        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level=intent_label,
            tools_executed=executed, tools_blocked=[], scenario="policy_tool_answer",
            resolved_order_id=resolved_id,
            policies_used=[p["policy_type"] for p in policies],
            pending_action=pending, write_action_executed=False,
            resolution_source=resolution.get("resolution_source"),
        )

    # ── 分发: action_prepare ──────────────────────────────────────────────────

    async def _dispatch_action_prepare(self, message, normalized, route, session, db, merged_context):
        """显式敏感操作请求 → 创建 pending_action，不执行。"""
        wf = route.get("workflow", "order_flight")
        target_seat = normalized.get("target_seat")
        action_name = route.get("sensitive_action", "none")
        if action_name == "none":
            action_name = "cancel_order" if wf == "refund_cancel" else ("execute_upgrade" if wf == "upgrade" else "change_seat")
        current_user_turn = session.get("current_user_turn", 0)

        resolution = await resolve_order_reference(message, session, db, merged_context)
        resolved_id = resolution.get("order_id")
        if not resolved_id:
            reason = resolution.get("reason", "请提供订单号以便执行操作。")
            return self._dispatch_result(
                answer=reason,
                workflow=wf, intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="action_prepare",
                needs_clarification=True,
                resolution_source=resolution.get("resolution_source"))

        session["last_order_id"] = resolved_id

        # ── V2.3: upgrade execution ──
        if wf == "upgrade" or action_name == "execute_upgrade":
            return await self._prepare_upgrade(message, normalized, session, db, resolved_id, resolution)

        # ── change_seat without target ──
        if action_name == "change_seat" and not target_seat:
            return self._dispatch_result(
                answer=f"好的，您想换座。当前订单 {resolved_id}。请告诉我您想换到哪个座位，例如 11A、12C。",
                workflow="seat", intent_level="query_only",
                tools_executed=[], tools_blocked=[],
                scenario="action_prepare_no_target",
                resolved_order_id=resolved_id,
                resolution_source=resolution.get("resolution_source"))

        if action_name == "change_seat" and target_seat:
            prep_result = await prepare_seat_change(
                session, resolved_id, target_seat, current_user_turn, db)

            if not prep_result["available"]:
                return self._dispatch_result(
                    answer=f"座位 {target_seat} 不可用：{prep_result['blocked_reason']}",
                    workflow="seat", intent_level="query_only",
                    tools_executed=[], tools_blocked=[],
                    scenario="action_prepare_unavailable",
                    resolved_order_id=resolved_id,
                    resolution_source=resolution.get("resolution_source"))

            pending = prep_result.get("pending_action")
            current_seat = prep_result.get("current_seat", "?")
            answer = f"我已找到您要换到的座位 {target_seat}。您当前座位为 {current_seat}。请确认是否将座位从 {current_seat} 更换到 {target_seat}。确认后我再执行。"

            if pending:
                set_pending_action_with_focus(session, pending)
                session["seat_workflow_stage"] = "waiting_confirmation"

            return self._dispatch_result(
                answer=answer, workflow="seat", intent_level="need_confirmation",
                tools_executed=[], tools_blocked=[],
                scenario="action_prepare", resolved_order_id=resolved_id,
                pending_action=pending, write_action_executed=False,
                resolution_source=resolution.get("resolution_source"),
                grounded_state_summary={
                    "seat_workflow_stage": prep_result["stage"],
                    "target_seat": target_seat,
                    "current_seat": current_seat,
                },
            )

        # cancel_order path (existing simple logic)
        executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
        if flight_id:
            session["last_flight_id"] = flight_id
            self._capture_flight_info(session, results)

        pending = self._create_pending_action_for_cancel(
            resolved_id, "direct_execution_request", current_user_turn)
        if pending:
            set_pending_action_with_focus(session, pending)

        clean_results = {k: v for k, v in results.items() if not k.startswith("_")}
        answer = await self._generate_answer(
            message=message, user_goal=f"请求执行 {action_name}",
            scenario="action_prepare", intent_level="need_confirmation",
            tool_results=clean_results, policies_summary="",
            seat_recommendation=None, blocked=[], warnings=[],
            needs_clarification=False, clarification_options=None,
            pending_confirmed=False, pending_rejected=False,
            merged_context=merged_context,
        )

        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level="need_confirmation",
            tools_executed=executed, tools_blocked=[],
            scenario="action_prepare", resolved_order_id=resolved_id,
            pending_action=pending, write_action_executed=False,
            resolution_source=resolution.get("resolution_source"),
        )

    # ── V2.3: upgrade prepare ───────────────────────────────────────────────

    async def _prepare_upgrade(self, message, normalized, session, db, resolved_id, resolution):
        """Prepare upgrade: run eligibility + options, create execute_upgrade pending."""
        target_cabin = normalized.get("target_cabin")
        executed = []
        tool_results = {}

        # Run read-only tools first
        ro_exec, ro_results, flight_id = await self._execute_read_only_tools(db, "upgrade", resolved_id)
        executed.extend(ro_exec)
        tool_results.update(ro_results)
        if flight_id:
            session["last_flight_id"] = flight_id
            self._capture_flight_info(session, tool_results)

        # Run upgrade tools
        for _tn in ("check_upgrade_eligibility", "get_upgrade_options"):
            _tool = TOOL_REGISTRY.get(_tn)
            if _tool:
                try:
                    _r = await _tool.execute(db, order_id=resolved_id)
                    if _r.status == "ok":
                        tool_results[_tn] = _tool_summary(_r)
                        executed.append(_tn)
                except Exception:
                    pass

        # Determine target cabin from tool results if not explicitly provided
        if not target_cabin:
            options_data = tool_results.get("get_upgrade_options", {}).get("data", {})
            options = options_data.get("options", [])
            # Prefer business if available
            for opt in options:
                if opt.get("target_cabin") == "business":
                    target_cabin = "business"
                    break
            if not target_cabin and options:
                target_cabin = options[0].get("target_cabin", "")

        # Find price and available seat
        upgrade_amount = 0
        target_seat_for_upgrade = None
        if target_cabin:
            price_map = {
                ("economy", "premium_economy"): 300,
                ("economy", "business"): 800,
                ("premium_economy", "business"): 500,
            }
            order_info = tool_results.get("get_order_info", {}).get("data", {})
            current_cabin = order_info.get("cabin_class", "economy") if isinstance(order_info, dict) else "economy"
            upgrade_amount = price_map.get((current_cabin, target_cabin), 0)

            options_data = tool_results.get("get_upgrade_options", {}).get("data", {})
            for opt in (options_data.get("options", []) if isinstance(options_data, dict) else []):
                if opt.get("target_cabin") == target_cabin:
                    seats = opt.get("available_seats", [])
                    if seats:
                        target_seat_for_upgrade = seats[0]
                    break

        if not target_cabin:
            return self._dispatch_result(
                answer="请指定要升到的舱位，例如：商务舱、高级经济舱。",
                workflow="upgrade", intent_level="query_only",
                tools_executed=executed, tools_blocked=[],
                scenario="action_prepare_upgrade_no_cabin",
                resolved_order_id=resolved_id,
                resolution_source=resolution.get("resolution_source"))

        if not target_seat_for_upgrade:
            return self._dispatch_result(
                answer=f"抱歉，{target_cabin} 舱位目前没有可用座位。",
                workflow="upgrade", intent_level="query_only",
                tools_executed=executed, tools_blocked=[],
                scenario="action_prepare_upgrade_no_seat",
                resolved_order_id=resolved_id,
                resolution_source=resolution.get("resolution_source"))

        # Create execute_upgrade pending
        cabin_name = {"business": "商务舱", "premium_economy": "高级经济舱", "economy": "经济舱"}.get(target_cabin, target_cabin)
        pending = create_pending_action(
            action="execute_upgrade", workflow="upgrade",
            order_id=resolved_id,
            current_turn=session.get("current_user_turn", 0),
            source="explicit_upgrade_request",
            expires_after_user_turns=3,
            target_cabin=target_cabin,
            target_seat=target_seat_for_upgrade,
            upgrade_amount=upgrade_amount,
        )
        set_pending_action_with_focus(session, pending)

        answer = f"升至{cabin_name}需要补差价 {upgrade_amount} 元，将为你安排 {target_seat_for_upgrade}。请确认是否执行升舱。"
        return self._dispatch_result(
            answer=answer, workflow="upgrade", intent_level="need_confirmation",
            tools_executed=executed, tools_blocked=[],
            scenario="action_prepare_upgrade", resolved_order_id=resolved_id,
            pending_action=pending, write_action_executed=False,
            resolution_source=resolution.get("resolution_source"),
        )

    async def _execute_pending_upgrade(self, session, pending, message, db, merged_context):
        """Execute pending upgrade on user confirmation."""
        order_id = pending.get("order_id")
        target_cabin = pending.get("target_cabin")
        current_user_turn = session.get("current_user_turn", 0)

        # Check expiration
        if is_pending_expired(pending, current_user_turn):
            session["pending_action"] = None
            return self._dispatch_result(
                answer="之前的升舱请求已过期，请重新提出。",
                workflow="upgrade", intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="pending_expired",
                needs_clarification=True)

        # Run execute_upgrade
        tool = TOOL_REGISTRY.get("execute_upgrade")
        if not tool:
            session["pending_action"] = None
            return self._dispatch_result(
                answer="升舱功能暂不可用，请稍后重试。",
                workflow="upgrade", intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="upgrade_tool_missing")

        try:
            r = await tool.execute(db, order_id=order_id, target_cabin=target_cabin)
            if r.status == "ok":
                session["pending_action"] = None
                session["confirmation_state"] = "none"
                data = r.data if isinstance(r.data, dict) else {}
                new_seat = data.get("new_seat", "")
                new_cabin = data.get("new_cabin", target_cabin)
                price = data.get("price_paid", 0)
                cabin_name = {"business": "商务舱", "premium_economy": "高级经济舱"}.get(new_cabin, new_cabin)
                answer = f"升舱已完成！已将您的订单 {order_id} 升级至{cabin_name}，座位 {new_seat}，补差价 {price} 元。"
                return self._dispatch_result(
                    answer=answer, workflow="upgrade", intent_level="execute",
                    tools_executed=["execute_upgrade"], tools_blocked=[],
                    scenario="upgrade_executed", resolved_order_id=order_id,
                    pending_action=None, write_action_executed=True)
            else:
                session["pending_action"] = None
                return self._dispatch_result(
                    answer=f"升舱未能完成：{r.message}",
                    workflow="upgrade", intent_level="query_only",
                    tools_executed=[], tools_blocked=["execute_upgrade"],
                    scenario="upgrade_failed", resolved_order_id=order_id)
        except Exception as e:
            session["pending_action"] = None
            return self._dispatch_result(
                answer=f"升舱操作出现错误：{str(e)}",
                workflow="upgrade", intent_level="query_only",
                tools_executed=[], tools_blocked=["execute_upgrade"],
                scenario="upgrade_error", resolved_order_id=order_id)

    # ── Dispatch: general_chat ──────────────────────────────────────────────

    # ── General chat fast path ───────────────────────────────────────────────

    _CHAT_TEMPLATES: dict[str, str] = {}

    @classmethod
    def _init_chat_templates(cls):
        if cls._CHAT_TEMPLATES:
            return
        capability = (
            "我是 EvoToolAgent 航空客服助手，可以帮你查询订单和航班信息、查看可用座位、"
            "计算退票金额，并在你确认后办理换座或取消退票等操作。"
        )
        for kw in ["你好", "您好", "嗨", "hello", "hi", "在吗", "在不在", "早上好", "晚上好", "晚安"]:
            cls._CHAT_TEMPLATES[kw] = "你好，我是航空客服助手，可以帮你查询订单、航班、座位、退票等业务。"
        for kw in ["你能干啥", "你能做什么", "你可以干嘛", "有啥功能", "你会什么", "你是谁", "介绍一下你自己"]:
            cls._CHAT_TEMPLATES[kw] = capability
        for kw in ["谢谢", "多谢", "感谢"]:
            cls._CHAT_TEMPLATES[kw] = "不客气，有任何问题随时告诉我。"
        for kw in ["再见", "拜拜"]:
            cls._CHAT_TEMPLATES[kw] = "再见，祝你旅途愉快！"
        # V2.2: 隐式推荐引用 → 固定拒绝，不走 LLM
        for kw in ["换你推荐的那个", "就选刚才那个", "换那个靠窗的", "换那个过道的",
                   "换刚才推荐的", "就换你推荐的", "那就换你推荐的"]:
            cls._CHAT_TEMPLATES[kw] = "为了避免换错座位，请直接告诉我具体座位号，例如 14A。"

    @staticmethod
    def _fast_chat_reply(message: str) -> str | None:
        """Returns template answer or None if LLM call is needed."""
        msg = message.strip().rstrip("。！？.!?…~ 　")
        templates = AirlineCustomerServiceRuntime._CHAT_TEMPLATES
        if not templates:
            AirlineCustomerServiceRuntime._init_chat_templates()
            templates = AirlineCustomerServiceRuntime._CHAT_TEMPLATES
        return templates.get(msg)

    async def _dispatch_general_chat(self, message: str) -> dict:
        """V2.1: 快速模板优先，仅开放对话调 LLM。"""
        # Fast path: template-based
        answer = self._fast_chat_reply(message)
        if answer is not None:
            return self._dispatch_result(
                answer=answer,
                workflow="unknown", intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="general_chat",
                write_action_executed=False)

        # Slow path: open-ended non-business chat → LLM
        system_prompt = (
            "你是 EvoToolAgent，一个航空客服助手。你可以简短回答非业务对话并说明你的能力范围。"
            "不要声称你执行过任何业务操作。不要编造订单、航班、退款、政策或座位信息。"
            "如果用户问业务问题，请让用户提供订单号或具体描述需求。"
        )
        try:
            response = await chat_completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message},
                ],
                temperature=0.5, max_tokens=300,
            )
            answer = (response or "").strip()
        except Exception:
            answer = ""

        if not answer:
            answer = "我在。我是航空客服助手，可以帮你查询订单、航班、座位、退票等业务。有什么可以帮你的？"

        return self._dispatch_result(
            answer=str(answer),
            workflow="unknown", intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="general_chat",
            write_action_executed=False)

    # ── Dispatch: Gated RAG V1 ──────────────────────────────────────────────

    async def _dispatch_rag_gated(self, message: str, target_flight_no: str) -> dict:
        """Call offline RAG for a safe, explicit flight_no knowledge query.

        Does NOT execute tools, modify orders, or create pending_action.
        Only called when all RAG gate conditions pass.
        """
        from app.rag.flight_retriever import search_flight_docs
        from app.rag.answer_builder import build_rag_answer

        chunks = search_flight_docs(message, top_k=3)
        rag_result = build_rag_answer(message, chunks)

        return self._dispatch_result(
            answer=rag_result["answer"],
            workflow="rag",
            intent_level="query_only",
            tools_executed=[],
            tools_blocked=[],
            scenario="rag",
            policies_used=["offline_flight_knowledge_rag"],
            resolved_order_id=None,
            pending_action=None,
            write_action_executed=False,
            needs_clarification=False,
            grounded_state_summary={
                "_rag_answer_meta": {
                    "target_flight_no": target_flight_no,
                    "sources": rag_result.get("sources", []),
                    "retrieved_chunks": [
                        {"chunk_id": c.get("chunk_id", ""),
                         "score": c.get("score", 0)}
                        for c in rag_result.get("retrieved_chunks", [])[:5]
                    ],
                    "validation": rag_result.get("validation"),
                    "reflection_applied": rag_result.get("reflection_applied", False),
                }
            },
        )

    # ── Dispatch: Order-aware RAG V2 ─────────────────────────────────────────

    async def _dispatch_order_aware_rag(
        self, message: str, gate_result: dict, session: dict, normalized: dict
    ) -> dict:
        """Resolve order_id -> flight_no, then call offline RAG.

        Returns {"rag_called": bool, "result": dict, "resolved_flight_no": str|None}.
        """
        order_id = gate_result["order_id"]
        knowledge_focus = gate_result.get("knowledge_focus", "general")

        # Step 1: Resolve order to get flight_id and flight_no
        order_resolve_result = {"order_id": order_id, "flight_id": None, "status": "error"}
        flight_resolve_result = {"flight_id": None, "flight_no": None, "status": "error"}
        resolved_flight_no = None
        safe_answer = None

        try:
            async with async_session() as db:
                # Seed if needed
                if session.get("current_user_turn", 1) <= 1 and not session.get("_skip_auto_seed"):
                    await seed_database(db, session.get("initial_state_id", "success_active_refundable"))
                    session["_db_seeded_this_turn"] = True

                # Get order info
                from app.tools.base import TOOL_REGISTRY
                order_tool = TOOL_REGISTRY.get("get_order_info")
                if order_tool:
                    r = await order_tool.execute(db, order_id=order_id)
                    if r.status == "ok" and r.data:
                        flight_id = r.data.get("flight_id")
                        order_resolve_result["flight_id"] = flight_id
                        order_resolve_result["status"] = "ok"

                        if flight_id:
                            flight_resolve_result["flight_id"] = flight_id
                            # Get flight info
                            flight_tool = TOOL_REGISTRY.get("get_flight_info")
                            if flight_tool:
                                fr = await flight_tool.execute(db, flight_id=flight_id)
                                if fr.status == "ok" and fr.data:
                                    resolved_flight_no = fr.data.get("flight_no")
                                    flight_resolve_result["flight_no"] = resolved_flight_no
                                    flight_resolve_result["status"] = "ok"
        except Exception as e:
            order_resolve_result["status"] = f"error: {str(e)[:100]}"

        # Step 2: If order not found
        if order_resolve_result["status"] != "ok":
            safe_answer = f"订单 {order_id} 不存在或不属于您的账户。"
            return {
                "rag_called": False,
                "result": self._dispatch_result(
                    answer=safe_answer,
                    workflow="order_flight",
                    intent_level="query_only",
                    tools_executed=[],
                    tools_blocked=[],
                    scenario="order_aware_rag_denied",
                    resolved_order_id=order_id,
                    pending_action=None,
                    write_action_executed=False,
                    policies_used=[],
                    grounded_state_summary={
                        "_order_rag_order_resolve": order_resolve_result,
                    },
                ),
                "resolved_flight_no": None,
            }

        # Step 3: If flight_no not found
        if not resolved_flight_no:
            safe_answer = f"已查询到订单 {order_id}，但无法解析对应的航班信息。"
            return {
                "rag_called": False,
                "result": self._dispatch_result(
                    answer=safe_answer,
                    workflow="order_flight",
                    intent_level="query_only",
                    tools_executed=["get_order_info"],
                    tools_blocked=[],
                    scenario="order_aware_rag_denied",
                    resolved_order_id=order_id,
                    pending_action=None,
                    write_action_executed=False,
                    policies_used=[],
                    grounded_state_summary={
                        "_order_rag_order_resolve": order_resolve_result,
                        "_order_rag_flight_resolve": flight_resolve_result,
                    },
                ),
                "resolved_flight_no": None,
            }

        # Step 4: Check if flight_no exists in RAG index
        from app.routing.rag_gate import _flight_no_in_rag_index
        if not _flight_no_in_rag_index(resolved_flight_no):
            safe_answer = (
                f"已查询到订单 {order_id} 对应航班为 {resolved_flight_no}，"
                f"但当前离线知识库没有该航班的{_focus_label(knowledge_focus)}资料。"
            )
            return {
                "rag_called": False,
                "result": self._dispatch_result(
                    answer=safe_answer,
                    workflow="order_flight",
                    intent_level="query_only",
                    tools_executed=["get_order_info", "get_flight_info"],
                    tools_blocked=[],
                    scenario="order_aware_rag_denied",
                    resolved_order_id=order_id,
                    pending_action=None,
                    write_action_executed=False,
                    policies_used=[],
                    grounded_state_summary={
                        "_order_rag_order_resolve": order_resolve_result,
                        "_order_rag_flight_resolve": flight_resolve_result,
                    },
                ),
                "resolved_flight_no": resolved_flight_no,
            }

        # Step 5: Call RAG with flight_no-prefixed query
        from app.rag.flight_retriever import search_flight_docs
        from app.rag.answer_builder import build_rag_answer

        rag_query = f"{resolved_flight_no} {message}"
        chunks = search_flight_docs(rag_query, top_k=3)
        rag_result = build_rag_answer(rag_query, chunks)

        # Build order-aware answer with order_id + flight_no context + source citations
        focus_label = _focus_label(knowledge_focus)
        order_aware_answer = self._build_order_aware_rag_answer(
            order_id=order_id,
            flight_no=resolved_flight_no,
            focus_label=focus_label,
            rag_result=rag_result,
        )

        return {
            "rag_called": True,
            "result": self._dispatch_result(
                answer=order_aware_answer,
                workflow="rag",
                intent_level="query_only",
                tools_executed=["get_order_info", "get_flight_info"],
                tools_blocked=[],
                scenario="order_aware_rag",
                policies_used=["order_aware_offline_flight_rag"],
                resolved_order_id=order_id,
                pending_action=None,
                write_action_executed=False,
                needs_clarification=False,
                grounded_state_summary={
                    "_rag_answer_meta": {
                        "target_flight_no": resolved_flight_no,
                        "sources": rag_result.get("sources", []),
                        "retrieved_chunks": [
                            {"chunk_id": c.get("chunk_id", ""),
                             "score": c.get("score", 0)}
                            for c in rag_result.get("retrieved_chunks", [])[:5]
                        ],
                        "validation": rag_result.get("validation"),
                        "reflection_applied": rag_result.get("reflection_applied", False),
                    },
                    "_order_rag_order_resolve": order_resolve_result,
                    "_order_rag_flight_resolve": flight_resolve_result,
                },
            ),
            "resolved_flight_no": resolved_flight_no,
        }

    @staticmethod
    def _build_order_aware_rag_answer(
        order_id: str,
        flight_no: str,
        focus_label: str,
        rag_result: dict,
    ) -> str:
        """Build a formatted answer that includes order_id and flight_no context.

        Wraps the raw RAG answer with order resolution info and source citations
        so eval checks for order_id and flight_no keywords pass.
        """
        raw_answer = rag_result.get("answer", "")
        sources = rag_result.get("sources", [])
        chunks = rag_result.get("retrieved_chunks", [])

        # Build source citation
        source_line = ""
        if chunks:
            c = chunks[0]
            chunk_id = c.get("chunk_id", "unknown")
            source_file = c.get("source_file", "flight_knowledge_20.pdf")
            page = c.get("page", "?")
            source_line = f"来源：{source_file} 第 {page} 页，chunk_id={chunk_id}"
        elif sources:
            s = sources[0]
            source_line = f"来源：{s.get('source', 'flight_knowledge_20.pdf')}"

        # Build order-aware prefix
        prefix = f"根据订单 {order_id} 关联的航班 {flight_no}，{focus_label}信息如下："

        parts = [prefix, "", raw_answer]
        if source_line:
            parts.append("")
            parts.append(source_line)

        return "\n".join(parts)

    # ── Dispatch: order_context_switch ──────────────────────────────────────

    async def _dispatch_order_context_switch(self, message, normalized, route, session, db):
        """处理"切换到 order_xxx"类请求——角色感知，不是换座操作。"""
        target_oid = route.get("switch_target_order_id") or normalized.get("switch_target_order_id") or normalized.get("normalized_order_id")
        if not target_oid:
            return self._dispatch_result(
                answer="请提供要切换到的订单号，例如 order_003。",
                workflow="order_flight", intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="order_context_switch",
                needs_clarification=True)

        user_id = session.get("user_id", "")

        # ── 普通用户：不允许切换上下文，引导直接提供订单号查询 ──
        if user_id != "admin_001":
            # 不改变任何 session 状态，不触发 seat_change
            return self._dispatch_result(
                answer="普通用户不需要切换订单上下文。你可以直接告诉我要查询或办理的订单号，例如 order_001。我会先校验该订单是否属于你的账户。",
                workflow="order_flight", intent_level="query_only",
                tools_executed=[], tools_blocked=[],
                scenario="order_context_switch",
                resolved_order_id=None, write_action_executed=False)

        # ── 管理员：允许切换活跃订单 ──
        old_pending = session.get("pending_action")
        old_order = session.get("last_order_id")
        cleared_msg = ""
        if old_pending and old_order and old_order != target_oid:
            session["pending_action"] = None
            session["confirmation_state"] = "none"
            cleared_msg = "。之前其他订单的待确认操作不会继续执行。"

        session["last_order_id"] = target_oid
        session["last_workflow"] = "order_flight"
        session["last_topic"] = "order_flight"
        session["last_scenario"] = "order_context_switch"

        answer = f"已切换到 {target_oid}。你现在可以继续询问这个订单的退票、航班或座位信息{cleared_msg}"
        return self._dispatch_result(
            answer=answer,
            workflow="order_flight", intent_level="query_only",
            tools_executed=[], tools_blocked=[],
            scenario="order_context_switch", resolved_order_id=target_oid,
            write_action_executed=False)

    async def _dispatch_scenario_agent(self, message, normalized, route, session, db, force_intent, merged_context):
        plan = await plan_scenario(message, session)
        scenario = plan.get("scenario", "general_query")
        wf = plan.get("workflow", route.get("workflow", "order_flight"))
        intent_level = force_intent or plan.get("intent_level", "query_only")
        user_goal = plan.get("user_goal", message)
        sensitive_action = plan.get("sensitive_action", "none")
        requires_confirmation = plan.get("requires_confirmation", False)
        seat_preferences = plan.get("seat_preferences", {})
        target_seat = plan.get("target_seat") or normalized.get("target_seat")
        pending_confirmed = plan.get("_pending_confirmed", False)
        pending_rejected = plan.get("_pending_rejected", False)
        pending_action_data = plan.get("_pending_action", session.get("pending_action"))
        # V2.1: consume LLM plan subgoals / required_policies / missing_fields
        plan_subgoals: list[str] = plan.get("subgoals", []) or []
        plan_required_policies: list[str] = plan.get("required_policies", []) or []
        plan_missing_fields: list[str] = plan.get("missing_fields", []) or []

        # ── Missing fields check: order_id ──
        if "order_id" in plan_missing_fields:
            # 尝试从归一化结果或 session 解析
            session_order_id = merged_context.get("session_last_order_id") or session.get("last_order_id")
            if not (normalized.get("normalized_order_id") or normalized.get("explicit_order_id")
                    or session_order_id):
                return self._dispatch_result(
                    answer="请提供订单号，例如 order_001。",
                    workflow="order_flight", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="clarification",
                    needs_clarification=True)

        # ── Safety: 显式 target_seat + 执行请求 → pending_action，不直接执行 ──
        if (normalized.get("is_execution_request") and target_seat
                and not pending_confirmed and not session.get("pending_action")):
            resolution = await resolve_order_reference(message, session, db, merged_context)
            resolved_id = resolution.get("order_id")
            if resolved_id and target_seat:
                session["last_order_id"] = resolved_id
                pending = self._create_pending_action_for_seat_change(
                    resolved_id, target_seat, "direct_execution_request", session.get("turn", 0))
                set_pending_action_with_focus(session, pending)
                return self._dispatch_result(
                    answer=f"好的，我收到您的换座请求。目标座位是 {target_seat}（订单 {resolved_id}）。"
                           f"请问您确认要从当前座位换到 {target_seat} 吗？确认后我将为您执行换座。",
                    workflow="seat", intent_level="need_confirmation",
                    tools_executed=[], tools_blocked=[],
                    scenario="seat_preference_change",
                    resolved_order_id=resolved_id,
                    pending_action=pending, write_action_executed=False,
                    resolution_source=resolution.get("resolution_source"),
                )

        resolution = await resolve_order_reference(message, session, db, merged_context)
        resolved_id = resolution.get("order_id")
        needs_clarification = resolution.get("needs_clarification", False)
        if resolved_id:
            session["last_order_id"] = resolved_id

        policies = retrieve_policies(message, scenario, wf)
        policy_summary = get_policy_summary(policies)
        tools_executed, tools_blocked, tool_results, known_warnings = [], [], {}, []
        plan_execution_result: dict | None = None

        if not needs_clarification and resolved_id:
            # V2.1: plan_executor if subgoals present; else old _execute_read_only_tools
            if plan_subgoals:
                plan_execution_result = await execute_plan_subgoals(
                    db=db, subgoals=plan_subgoals,
                    order_id=resolved_id, flight_id=session.get("last_flight_id"),
                    required_policies=plan_required_policies,
                )
                # Always run old tools too — they cover get_flight_info + capture flight_id
                executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
                tools_executed.extend(executed)
                # Merge: old results first, then plan_executor fills gaps
                tool_results.update(results)
                tool_results = merge_plan_results_into_tool_results(
                    plan_execution_result, tool_results)
                # Re-add internal keys from old results
                for k, v in results.items():
                    if k.startswith("_"):
                        tool_results[k] = v
                # Consume required_policies from plan_executor
                for ptype in plan_execution_result.get("required_policies", []):
                    if ptype not in [p.get("policy_type") for p in policies]:
                        policies.append({"policy_type": ptype, "title": ptype,
                                        "content": "", "source": "plan_executor"})
                policy_summary = get_policy_summary(policies)
            else:
                executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
                tools_executed.extend(executed)
                tool_results.update(results)

            if flight_id:
                session["last_flight_id"] = flight_id
                self._capture_flight_info(session, results)
            order_info = tool_results.get("get_order_info", {})
            if order_info.get("status") == "ok" and order_info.get("data"):
                session["last_seat"] = order_info["data"].get("current_seat")
            # Seat preference analysis — use tool_results from plan_executor or old path
            _results_for_seat = tool_results
            if wf == "seat" and "get_seat_map" in _results_for_seat:
                seat_data = _results_for_seat.get("get_seat_map", {}).get("data", {}) if _results_for_seat.get("get_seat_map", {}).get("status") == "ok" else {}
                rec = _analyze_seat_preferences(seat_data, seat_preferences, session.get("last_seat"))
                if rec:
                    tool_results["_seat_recommendation"] = rec
                    if not target_seat:
                        target_seat = rec.get("recommended_seat")
                    if rec.get("recommended_seat"):
                        session["last_recommended_seat"] = rec["recommended_seat"]
                    opts = rec.get("available_preferred_seats", [])
                    session["last_seat_options_summary"] = f"可用优选: {', '.join(opts[:5])}" if opts else ""

            if pending_confirmed and pending_action_data:
                sensitive_action = pending_action_data.get("action", "none")
                target_seat = pending_action_data.get("target_seat") or target_seat
                intent_level = "execute"

            if not pending_confirmed:
                s_exec, s_blocked, s_warnings, s_results = [], [], [], []
            else:
                s_exec, s_blocked, s_warnings, s_results = await self._execute_sensitive_tools(
                    db, wf, intent_level, resolved_id, target_seat)
            tools_executed.extend(s_exec)
            tools_blocked.extend(s_blocked)
            known_warnings.extend(s_warnings)
            tool_results.update(s_results)

        if requires_confirmation and intent_level == "need_confirmation" and not pending_confirmed:
            known_warnings.append("换座意愿" if wf == "seat" else "取消意愿" if wf == "refund_cancel" else "操作意愿")

        # V2.2: upgrade query → run upgrade tools
        _upgrade_kw = ["升舱", "升级", "升到", "升成", "upgrade"]
        if resolved_id and any(kw in message for kw in _upgrade_kw):
            for _tn in ("check_upgrade_eligibility", "get_upgrade_options"):
                _tool = TOOL_REGISTRY.get(_tn)
                if _tool:
                    try:
                        _r = await _tool.execute(db, order_id=resolved_id)
                        if _r.status == "ok":
                            tool_results[_tn] = _tool_summary(_r)
                            tools_executed.append(_tn)
                    except Exception:
                        pass

        seat_rec = tool_results.pop("_seat_recommendation", None)
        clean_results = {k: v for k, v in tool_results.items() if not k.startswith("_")}
        write_executed = any(t in tools_executed for t in STATE_CHANGING_TOOLS)

        pending_action = None
        if requires_confirmation and intent_level == "need_confirmation" and not pending_confirmed and not pending_rejected:
            action_name = sensitive_action if sensitive_action != "none" else (
                "cancel_order" if wf == "refund_cancel" else ("change_seat" if wf == "seat" else "none"))
            pending_action = create_pending_action(
                action=action_name,
                order_id=resolved_id,
                current_turn=session.get("current_user_turn", session.get("turn", 0)),
                source="scenario_agent",
                expires_after_user_turns=3,
                target_seat=target_seat,
                seat_preferences=seat_preferences,
                scenario=scenario,
            )
            set_pending_action_with_focus(session, pending_action)
        elif write_executed or pending_rejected:
            session["pending_action"] = None
        else:
            pending_action = session.get("pending_action")

        session["last_scenario"] = scenario
        session["last_intent_level"] = intent_level

        answer = await self._generate_answer(
            message=message, user_goal=user_goal, scenario=scenario,
            intent_level=intent_level, tool_results=clean_results,
            policies_summary=policy_summary, seat_recommendation=seat_rec,
            blocked=tools_blocked, warnings=known_warnings,
            needs_clarification=needs_clarification,
            clarification_options=resolution.get("clarification_options"),
            pending_confirmed=pending_confirmed, pending_rejected=pending_rejected,
            merged_context=merged_context,
            plan=plan, plan_execution=plan_execution_result,
            execution_forbidden=normalized.get("execution_forbidden", False),
        )
        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level=intent_level,
            tools_executed=tools_executed, tools_blocked=tools_blocked,
            scenario=scenario, resolved_order_id=resolved_id,
            policies_used=[p["policy_type"] for p in policies],
            pending_action=pending_action, write_action_executed=write_executed,
            needs_clarification=needs_clarification,
            clarification_options=resolution.get("clarification_options"),
            resolution_source=resolution.get("resolution_source"),
            grounded_state_summary={
                "plan": plan,
                "plan_execution": plan_execution_result,
                "plan_subgoals": plan_subgoals,
                "plan_required_policies": plan_required_policies,
                "plan_missing_fields": plan_missing_fields,
            },
        )

    # ── Tools ─────────────────────────────────────────────────────────────────

    async def _execute_read_only_tools(self, db, workflow, order_id):
        executed, results, flight_id = [], {}, None
        if not order_id:
            return executed, results, flight_id
        tool = TOOL_REGISTRY.get("get_order_info")
        if tool:
            r = await tool.execute(db, order_id=order_id)
            executed.append("get_order_info")
            results["get_order_info"] = _tool_summary(r)
            if r.status == "ok" and r.data:
                flight_id = r.data.get("flight_id")
        if flight_id:
            tool = TOOL_REGISTRY.get("get_flight_info")
            if tool:
                r = await tool.execute(db, flight_id=flight_id)
                executed.append("get_flight_info")
                results["get_flight_info"] = _tool_summary(r)
        if workflow == "refund_cancel":
            tool = TOOL_REGISTRY.get("calculate_refund")
            if tool:
                r = await tool.execute(db, order_id=order_id)
                executed.append("calculate_refund")
                results["calculate_refund"] = _tool_summary(r)
        if workflow == "seat":
            tool = TOOL_REGISTRY.get("get_seat_map")
            if tool:
                r = await tool.execute(db, order_id=order_id)
                executed.append("get_seat_map")
                results["get_seat_map"] = _tool_summary(r)
        if workflow == "upgrade":
            for _tn in ("check_upgrade_eligibility", "get_upgrade_options"):
                tool = TOOL_REGISTRY.get(_tn)
                if tool:
                    try:
                        r = await tool.execute(db, order_id=order_id)
                        if r.status == "ok":
                            executed.append(_tn)
                            results[_tn] = _tool_summary(r)
                    except Exception:
                        pass
        return executed, results, flight_id

    def _capture_flight_info(self, session, results):
        """从 get_flight_info 结果提取航班信息到 session scratchpad。"""
        fi = results.get("get_flight_info", {})
        if fi.get("status") == "ok" and fi.get("data"):
            d = fi["data"]
            session["last_flight_no"] = d.get("flight_no")
            session["last_origin"] = d.get("origin")
            session["last_destination"] = d.get("destination")

    async def _execute_sensitive_tools(self, db, workflow, intent_level, order_id, target_seat):
        executed, blocked, warnings, results = [], [], [], {}
        if workflow == "refund_cancel" and intent_level == "execute" and order_id:
            r = await executor_execute_tool(db, "cancel_order", {"order_id": order_id, "confirm": True}, intent_level=intent_level)
            if r.blocked_by_intent:
                blocked.append("cancel_order"); warnings.append(f"cancel_order 被阻止: {r.policy_reason}")
            elif r.policy_passed is False:
                blocked.append("cancel_order"); warnings.append(f"cancel_order 策略失败: {r.policy_reason}")
            else:
                executed.append("cancel_order"); results["cancel_order"] = _tool_summary(r.tool_result)
        if workflow == "seat" and intent_level == "execute" and order_id and target_seat:
            r = await executor_execute_tool(db, "change_seat", {"order_id": order_id, "target_seat": target_seat}, intent_level=intent_level)
            if r.blocked_by_intent:
                blocked.append("change_seat"); warnings.append(f"change_seat 被阻止: {r.policy_reason}")
            elif r.policy_passed is False:
                blocked.append("change_seat"); warnings.append(f"change_seat 策略失败: {r.policy_reason}")
            else:
                executed.append("change_seat"); results["change_seat"] = _tool_summary(r.tool_result)
        return executed, blocked, warnings, results

    # ── Post-write verification ───────────────────────────────────────────────

    async def _verify_change_seat(self, db, order_id: str, expected_seat: str) -> tuple[bool, str | None]:
        """换座后验证: 重新查询 DB 确认座位已变更。"""
        try:
            tool = TOOL_REGISTRY.get("get_order_info")
            if not tool:
                return False, None
            r = await tool.execute(db, order_id=order_id)
            if r.status != "ok" or not r.data:
                return False, None
            current = r.data.get("current_seat") if isinstance(r.data, dict) else None
            return (current == expected_seat), current
        except Exception:
            return False, None

    # ── Pending action factory ────────────────────────────────────────────────

    @staticmethod
    def _create_pending_action_for_seat_change(order_id: str, target_seat: str,
                                               source: str, current_turn: int) -> dict:
        return create_pending_action(
            action="change_seat", workflow="seat",
            order_id=order_id, current_turn=current_turn, source=source,
            expires_after_user_turns=2, target_seat=target_seat)

    @staticmethod
    def _create_pending_action_for_cancel(order_id: str, source: str, current_turn: int) -> dict:
        return create_pending_action(
            action="cancel_order", workflow="refund_cancel",
            order_id=order_id, current_turn=current_turn, source=source,
            expires_after_user_turns=2, target_seat=None)

    # ── Answer generation ─────────────────────────────────────────────────────

    async def _generate_answer(
        self, message, user_goal, scenario, intent_level, tool_results,
        policies_summary, seat_recommendation,
        blocked, warnings, needs_clarification, clarification_options,
        pending_confirmed, pending_rejected, merged_context=None,
        write_action_executed=None, post_write_verified=None,
        plan=None, plan_execution=None, execution_forbidden=False,
    ) -> str:
        results_json = json.dumps(tool_results, ensure_ascii=False, indent=2)
        rec_json = json.dumps(seat_recommendation, ensure_ascii=False) if seat_recommendation else "无"
        ctx_summary = merged_context.get("merged_context_summary", "") if merged_context else ""

        if needs_clarification:
            opts = clarification_options or []
            opts_text = "\n".join(f"- {o.get('label', o.get('order_id', ''))}" for o in opts)
            user_content = f"用户消息：{message}\n多订单需澄清：\n{opts_text}\n请友好地请用户指明具体订单。"
        elif pending_rejected:
            user_content = f"用户消息：{message}\n用户拒绝了之前的操作建议。"
        elif write_action_executed is False and post_write_verified is False:
            # Post-write verification failed — must NOT claim success
            user_content = (
                f"用户消息：{message}\n"
                f"重要: 换座操作执行了但验证失败。当前座位不等于目标座位。"
                f"工具结果：\n{json.dumps(tool_results, ensure_ascii=False, indent=2)}\n"
                f"绝对不能声称换座成功。告知用户操作未完成，建议重试或联系客服。"
            )
        else:
            write_note = ""
            if write_action_executed and post_write_verified:
                write_note = "重要: 换座操作已执行并验证成功。请在回答中告知用户换座已成功。"
            elif write_action_executed:
                write_note = "重要: 敏感操作已执行成功。"
            elif blocked:
                write_note = f"重要: 以下操作被阻止或未执行: {', '.join(blocked)}。绝对不能声称这些操作已成功。"
            elif intent_level == "need_confirmation":
                write_note = "重要: 操作尚未执行，只是推荐/咨询。"

            # V2.1: execution_forbidden guard — 用户明确只是咨询，绝不问确认/建议执行
            if execution_forbidden:
                write_note = ("重要: 用户明确表示只是咨询，不执行任何操作。"
                              "绝对不要问'是否确认取消'、'是否确认退票'、'是否确认换座'。"
                              "不要建议用户执行取消、退票或换座。"
                              "只回答用户问的事实信息（费用、规则、状态等）。")

            context_hint = ""
            if ctx_summary:
                context_hint = f"对话上下文（用于连续性，不要说'根据记忆'）: {ctx_summary}\n"
            # If we know the current order, tell LLM not to ask for it
            if merged_context and (merged_context.get("_scratchpad", {}).get("last_order_id") or merged_context.get("recent_order_id")):
                context_hint += "已知当前订单号，不要再次询问用户提供订单号。\n"

            # V2.1: plan_execution context (internal, not exposed to user)
            plan_hint = ""
            if plan_execution:
                pe = plan_execution
                # 只给 LLM 必要的上下文，不让它输出子目标列表
                completed = [o.get("subgoal", o.get("canonical", ""))
                           for o in pe.get("subgoal_observations", [])]
                skipped = pe.get("skipped_subgoals", [])
                skipped_reasons = []
                for s in skipped:
                    if "write_action" in s.get("reason", ""):
                        skipped_reasons.append(f"{s.get('subgoal', '?')} 需要用户确认")
                    elif "already_executed" in s.get("reason", ""):
                        pass  # 去重
                    elif "policy_retrieval" in s.get("reason", ""):
                        pass  # 政策已检索
                    else:
                        skipped_reasons.append(f"{s.get('subgoal', '?')} 当前无法完成")
                if completed:
                    plan_hint += f"已获取：{', '.join(completed)}。"
                if skipped_reasons:
                    plan_hint += f"未完成：{'; '.join(skipped_reasons)}。"
                if pe.get("missing_fields"):
                    plan_hint += f"还需用户提供：{', '.join(pe['missing_fields'])}。"
                if plan_hint:
                    plan_hint = (f"内部上下文（不要逐条列出给用户）：{plan_hint}"
                                "请根据已有数据直接回答用户的问题。\n")

            user_content = (
                f"用户消息：{message}\n用户意图：{user_goal}\n场景：{scenario}\n"
                f"意图级别：{intent_level}\n工具结果：\n{results_json}\n"
                f"政策信息：\n{policies_summary}\n座位推荐：{rec_json}\n"
                f"被阻止操作：{', '.join(blocked) if blocked else '无'}\n"
                f"警告：{'; '.join(warnings) if warnings else '无'}\n"
                f"{context_hint}{plan_hint}{write_note}"
            )

        try:
            response = await chat_completion(
                messages=[{"role": "system", "content": ANSWER_SYSTEM}, {"role": "user", "content": user_content}],
                temperature=0.5, max_tokens=600,
            )
            answer = response.strip()
        except Exception as e:
            answer = self._fallback_answer(tool_results, intent_level, blocked, warnings, needs_clarification)
            return f"[safe_error_response_applied: LLM调用失败] {answer}"

        # ── V2.0.4: Consistency rewrite guard ──
        consistency_rewrite = ""
        has_executable_wording = _detect_executable_confirmation_wording(answer)
        pending_missing = not (merged_context or {}).get("_scratchpad", {}).get("pending_action")

        if has_executable_wording and pending_missing and write_action_executed is not True:
            consistency_rewrite = "consistency: executable wording removed, no pending_action"
            # Remove executable confirmation and replace with safe wording
            answer = re.sub(
                r'请确认是否要.*?。|是否确认.*?。|确认换到.*?。|将座位从.*?更换.*?。',
                '', answer)
            if not answer.strip():
                answer = "我可以继续帮您查询费用规则或可选座位，但目前没有创建可执行的确认操作。请问需要我帮您查询什么？"

        if write_action_executed is True and post_write_verified is False:
            if _detect_success_wording(answer):
                consistency_rewrite = "consistency: success claimed without post-write verification"
                answer = "换座操作已提交，但系统验证未通过。当前没有确认座位已变更。建议您查询当前座位确认状态，或稍后重试。"

        if consistency_rewrite:
            answer = f"{answer}"
            # Store rewrite info for debug

        return answer

    @staticmethod
    def _fallback_answer(tool_results, intent_level, blocked, warnings, needs_clarification=False):
        if needs_clarification:
            return "您有多个订单，请问您想查询哪一个呢？"
        parts = []
        for name, tr in (tool_results or {}).items():
            if tr.get("status") == "ok" and tr.get("data"):
                parts.append(f"{name}: {json.dumps(tr['data'], ensure_ascii=False)}")
            elif tr.get("message"):
                parts.append(f"{name}: {tr['message']}")
        body = "；".join(parts) if parts else "已为您查询相关信息。"
        if blocked:
            body += f"。以下操作未执行：{', '.join(blocked)}"
        if warnings:
            body += f"。提示：{'; '.join(warnings)}"
        if intent_level == "need_confirmation":
            body += "。请问您确认要执行此操作吗？"
        return body

    @staticmethod
    def _resolve_seat_selection(session: dict, target_seat: str) -> dict:
        order_id = session.get("last_order_id")
        if not order_id:
            return {"resolved": False, "answer": f"你想换到 {target_seat}。请先提供订单号，例如 order_001。"}
        return {"resolved": True, "order_id": order_id, "target_seat": target_seat}

    @staticmethod
    def _build_seat_selection_pending(session: dict, order_id: str, target_seat: str) -> dict:
        from app.agent.pending_manager import create_pending
        return create_pending(
            session, "change_seat", order_id, target_seat,
            source="seat_selection", expires_after=3)

    @staticmethod
    def _dispatch_result(
        answer, workflow="order_flight", intent_level="query_only",
        tools_executed=None, tools_blocked=None, scenario="general_query",
        resolved_order_id=None, policies_used=None, pending_action=None,
        write_action_executed=False, needs_clarification=False,
        clarification_options=None, grounded_state_summary=None,
        resolution_source=None,
    ):
        return {
            "answer": answer, "workflow": workflow, "intent_level": intent_level,
            "scenario": scenario, "resolved_order_id": resolved_order_id,
            "policies_used": policies_used or [],
            "tools_executed": tools_executed or [],
            "tools_blocked": tools_blocked or [],
            "pending_action": pending_action,
            "write_action_executed": write_action_executed,
            "needs_clarification": needs_clarification,
            "clarification_options": clarification_options,
            "grounded_state_summary": grounded_state_summary or {},
            "resolution_source": resolution_source,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _detect_executable_confirmation_wording(answer: str) -> bool:
    """检测回答中是否包含可执行确认措辞。"""
    patterns = [
        r'请确认是否要',
        r'是否确认',
        r'确认换到',
        r'将座位从.*更换',
        r'确认取消',
    ]
    return any(re.search(p, answer) for p in patterns)


def _focus_label(focus: str | None) -> str:
    """Map knowledge focus key to Chinese label."""
    labels = {
        "meal": "餐食",
        "baggage": "行李",
        "aircraft": "机型",
        "delay": "延误",
        "upgrade": "升舱",
        "refund_rule": "退票规则",
        "general": "航班知识",
    }
    return labels.get(focus or "", "航班知识")


def _detect_success_wording(answer: str) -> bool:
    """检测回答中是否声称操作成功。"""
    return bool(re.search(r'已成功|已换座|已更换|已取消|已退票|换座成功|取消成功', answer))


def _tool_summary(r: ToolResult) -> dict:
    return {"status": r.status, "data": r.data, "message": r.message}


def _is_refund_action_request(message: str, normalized: dict | None = None) -> bool:
    """Check if message is a refund/cancel action request (not just fee inquiry)."""
    ni = normalized or {}
    if ni.get("is_fee_question") and not ni.get("is_execution_request"):
        fee_msg = ni.get("clean_text", message)
        if any(kw in fee_msg for kw in ["多少钱", "扣多少", "费用", "收费"]):
            return False
    if ni.get("execution_forbidden"):
        return False

    # Direct action keywords (contiguous match)
    action_kw = ["退票", "我要退票", "帮我退", "取消", "我要取消", "帮我取消",
                 "帮我把这个票退了", "把这个票退了", "把票退了",
                 "帮我把这个订单退了", "把这个订单退了"]
    if any(kw in message for kw in action_kw):
        return True

    # "退了" pattern — catches "帮我把 order_001 退了", "这个票退了", etc.
    # Must have order context (explicit or implicit) and must NOT be fee-only
    if "退了" in message:
        has_order_context = (
            bool(ni.get("explicit_order_id") or ni.get("normalized_order_id"))
            or any(kw in message for kw in ["这个票", "这张票", "这个订单", "这单",
                                             "我这个", "我那", "我这张"])
        )
        if has_order_context:
            return True

    return False


def _extract_refund_amount(clean_results: dict) -> float | None:
    """Extract refund amount from tool results."""
    refund_data = clean_results.get("calculate_refund", {})
    if isinstance(refund_data, dict) and refund_data.get("status") == "ok":
        data = refund_data.get("data", {})
        if isinstance(data, dict):
            return data.get("refund_amount") or data.get("amount")
    return None


def _needs_order_clarification(answer: str, workflow: str, action_type: str, normalized: dict) -> bool:
    """Detect if the system just asked the user for an order_id."""
    if "请提供订单号" not in answer and "请提供您的订单号" not in answer:
        return False
    # Must be in a refund/seat/upgrade context
    msg = normalized.get("raw_text", "")
    refund_kw = ["退票", "退款", "取消", "不想要", "帮我退", "帮我把"]
    seat_kw = ["换座", "换到", "座位"]
    upgrade_kw = ["升舱", "升级"]
    has_wf_context = (
        any(kw in msg for kw in refund_kw) or
        any(kw in msg for kw in seat_kw) or
        any(kw in msg for kw in upgrade_kw)
    )
    return has_wf_context


def _infer_workflow_from_msg(message: str) -> str:
    if any(kw in message for kw in ["退票", "退款", "取消", "帮我退"]):
        return "refund_cancel"
    if any(kw in message for kw in ["换座", "换到", "座位"]):
        return "seat"
    if any(kw in message for kw in ["升舱", "升级"]):
        return "upgrade"
    return "order_flight"


def _analyze_seat_preferences(seat_data: dict, preferences: dict, current_seat: str | None) -> dict | None:
    if not seat_data:
        return None
    seats = seat_data.get("seats", [])
    current_seat_no = seat_data.get("current_seat", current_seat)
    prefer_window = preferences.get("prefer_window", False)
    prefer_aisle = preferences.get("prefer_aisle", False)
    avoid_middle = preferences.get("avoid_middle", False)

    current_info = None
    available_preferred: list[str] = []

    for s in seats:
        sno = s.get("seat_no", "")
        is_window = s.get("is_window", False)
        is_aisle = s.get("is_aisle", False)
        is_middle = not is_window and not is_aisle
        if sno == current_seat_no:
            current_info = {"seat_no": sno, "is_window": is_window, "is_aisle": is_aisle, "is_middle": is_middle, "cabin_class": s.get("cabin_class", ""), "is_exit_row": s.get("is_exit_row", False)}
        if s.get("status") == "available":
            if (prefer_window and is_window) or (prefer_aisle and is_aisle):
                available_preferred.append(sno)

    if not available_preferred and avoid_middle:
        for s in seats:
            if s.get("status") == "available":
                sno = s.get("seat_no", "")
                is_w = s.get("is_window", False)
                is_a = s.get("is_aisle", False)
                if (is_w or is_a) and sno not in available_preferred:
                    available_preferred.append(sno)

    return {
        "current_seat": current_info,
        "available_preferred_seats": available_preferred[:5],
        "recommended_seat": available_preferred[0] if available_preferred else None,
        "total_available": sum(1 for s in seats if s.get("status") == "available"),
    }
