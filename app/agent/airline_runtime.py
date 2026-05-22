"""V2.0.3.1 航空客服 Runtime — session scratchpad + merged_context + Mem0。

flow: msg → build_scratchpad → build_merged_context → normalize → route → dispatch → store → answer
"""

import json
import re
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.llm import chat_completion
from app.storage.database import async_session
from app.storage.seed import seed_database
from app.tools.base import TOOL_REGISTRY, ToolResult

from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool  # noqa: F401, E402

from app.agent.executor import execute_tool as executor_execute_tool
from app.agent.scenario_planner import plan_scenario
from app.agent.order_resolver import resolve_order_reference
from app.agent.input_normalizer import normalize_user_input
from app.agent.intent_router import route_intent, READ_ONLY_ROUTES, STATE_CHANGING_TOOLS
from app.agent.seat_change_workflow import prepare_seat_change, execute_pending_seat_change, verify_order_seat
from app.knowledge.policy_retriever import retrieve_policies, get_policy_summary
from app.memory.mem0_adapter import Mem0MemoryAdapter
from app.core.config import settings as app_settings

# ═══════════════════════════════════════════════════════════════════════════════
# Session store + Mem0
# ═══════════════════════════════════════════════════════════════════════════════

_SESSIONS: dict[str, dict] = {}
_MEM0: Mem0MemoryAdapter | None = None


def _get_mem0() -> Mem0MemoryAdapter:
    global _MEM0
    if _MEM0 is None:
        _MEM0 = Mem0MemoryAdapter(
            llm_api_key=app_settings.LLM_API_KEY,
            llm_base_url=app_settings.LLM_BASE_URL,
        )
    return _MEM0


def _get_or_create_session(session_id: str | None, user_id: str) -> tuple[str, dict]:
    sid = session_id or f"sess_{uuid.uuid4().hex[:8]}"
    if sid not in _SESSIONS:
        _SESSIONS[sid] = {
            "session_id": sid, "user_id": user_id,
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
    return sid, _SESSIONS[sid]


def _session_summary(state: dict) -> dict:
    return {
        "session_id": state["session_id"], "user_id": state["user_id"],
        "last_order_id": state["last_order_id"], "last_flight_id": state["last_flight_id"],
        "last_seat": state["last_seat"], "pending_action": state["pending_action"],
        "last_scenario": state["last_scenario"], "last_route": state["last_route"],
        "last_workflow": state["last_workflow"], "last_topic": state["last_topic"],
        "turn": state["turn"],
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
- **关键**: 如果系统已知当前订单号，不要再次询问用户提供订单号。"""


# ═══════════════════════════════════════════════════════════════════════════════
# Runtime
# ═══════════════════════════════════════════════════════════════════════════════

class AirlineCustomerServiceRuntime:
    """V2.0.3.1 航空客服 Runtime — session scratchpad + merged_context + Mem0."""

    async def handle_message(
        self, message: str, session_state: dict | None = None
    ) -> dict:
        state = session_state or {}
        session_id = state.get("session_id", "")
        user_id = state.get("user_id", "user_001")
        initial_state_id = state.get("initial_state_id", "success_active_refundable")

        # V2.0.4: 诊断 session 连接
        is_new_session = False
        if not session_id or session_id not in _SESSIONS:
            is_new_session = True

        sid, session = _get_or_create_session(session_id, user_id)
        session["turn"] += 1
        session["_is_new_session"] = is_new_session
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

        # ── 2. 意图路由 ──
        route = route_intent(normalized, session, merged_context)
        route_name = route["route"]
        memory_used_for_routing = route.get("memory_used_for_routing", False)

        # ── 3. 分发 ──
        result = await self._dispatch(message, normalized, route, session, initial_state_id, merged_context)

        # ── 4. 更新 session scratchpad ──
        self._update_scratchpad(session, normalized, route, result)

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

        return {
            "answer": result["answer"],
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
        result_pending = result.get("pending_action")
        if result_pending:
            session["pending_action"] = result_pending
            session["confirmation_state"] = "pending_action"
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
            if session.get("current_user_turn", 1) <= 1:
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
                old = pending.get("current_seat", "?")
                new = wf_result["verified_current_seat"]
                answer = f"已为您将座位从 {old} 更换到 {new}，并已验证当前座位为 {new}。"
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
        created_turn = pending.get("created_user_turn") or pending.get("created_turn", 0)
        expires_after = pending.get("expires_after_user_turns") or pending.get("expires_after_turns", 3)
        if created_turn and current_user_turn - created_turn > expires_after:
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
        answer = await self._generate_answer(
            message=message, user_goal=normalized.get("clean_text", message),
            scenario="policy_inquiry", intent_level="query_only",
            tool_results={}, policies_summary=policy_summary,
            seat_recommendation=None,
            blocked=[], warnings=["纯政策咨询，未执行数据库操作。"] if policies else [],
            needs_clarification=False, clarification_options=None,
            pending_confirmed=False, pending_rejected=False,
            merged_context=merged_context,
        )
        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="policy_inquiry",
            policies_used=[p["policy_type"] for p in policies],
            pending_action=session.get("pending_action"),
            write_action_executed=False,
        )

    async def _dispatch_simple_rule(self, message, normalized, route, session, db, merged_context):
        wf = route.get("workflow", "order_flight")
        resolution = await resolve_order_reference(message, session, db, merged_context)
        resolved_id = resolution.get("order_id")
        if not resolved_id:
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
        intent_label = "need_confirmation"
        if wf == "seat" and seat_rec and seat_rec.get("recommended_seat"):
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
        elif wf == "seat" and seat_rec and not seat_rec.get("recommended_seat"):
            # No preferred seats available but seat data was fetched
            # Set intent to query_only — don't create pending without a target
            intent_label = "query_only"
        elif wf == "refund_cancel" and normalized.get("action_type") == "possibility_inquiry":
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
        elif normalized.get("action_type") in ("status_query", "fee_inquiry", "policy_question"):
            intent_label = "query_only"
        if pending:
            session["pending_action"] = pending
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
        action_name = "cancel_order" if wf == "refund_cancel" else "change_seat"
        current_user_turn = session.get("current_user_turn", 0)

        resolution = await resolve_order_reference(message, session, db, merged_context)
        resolved_id = resolution.get("order_id")
        if not resolved_id:
            return self._dispatch_result(
                answer="请提供订单号以便执行操作。",
                workflow=wf, intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="action_prepare",
                needs_clarification=True,
                resolution_source=resolution.get("resolution_source"))

        session["last_order_id"] = resolved_id

        # V2.0.4: delegate to seat_change_workflow.prepare for change_seat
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

            # 诊断：直接把 prep_result 的关键字段写入 session，确保 response 可见
            if pending:
                session["pending_action"] = pending
                session["confirmation_state"] = "pending_action"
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
            session["pending_action"] = pending
            session["confirmation_state"] = "pending_action"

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

        # ── Safety: 显式 target_seat + 执行请求 → pending_action，不直接执行 ──
        if (normalized.get("is_execution_request") and target_seat
                and not pending_confirmed and not session.get("pending_action")):
            resolution = await resolve_order_reference(message, session, db, merged_context)
            resolved_id = resolution.get("order_id")
            if resolved_id and target_seat:
                session["last_order_id"] = resolved_id
                pending = self._create_pending_action_for_seat_change(
                    resolved_id, target_seat, "direct_execution_request", session.get("turn", 0))
                session["pending_action"] = pending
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

        if not needs_clarification and resolved_id:
            executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
            tools_executed.extend(executed)
            tool_results.update(results)
            if flight_id:
                session["last_flight_id"] = flight_id
                self._capture_flight_info(session, results)
            order_info = tool_results.get("get_order_info", {})
            if order_info.get("status") == "ok" and order_info.get("data"):
                session["last_seat"] = order_info["data"].get("current_seat")
            if wf == "seat" and "get_seat_map" in results:
                seat_data = results.get("get_seat_map", {}).get("data", {}) if results["get_seat_map"]["status"] == "ok" else {}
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

        seat_rec = tool_results.pop("_seat_recommendation", None)
        clean_results = {k: v for k, v in tool_results.items() if not k.startswith("_")}
        write_executed = any(t in tools_executed for t in STATE_CHANGING_TOOLS)

        pending_action = None
        if requires_confirmation and intent_level == "need_confirmation" and not pending_confirmed and not pending_rejected:
            action_name = sensitive_action if sensitive_action != "none" else (
                "cancel_order" if wf == "refund_cancel" else ("change_seat" if wf == "seat" else "none"))
            pending_action = {
                "action_name": action_name,
                "action": action_name,
                "order_id": resolved_id, "target_seat": target_seat,
                "seat_preferences": seat_preferences, "scenario": scenario,
                "status": "waiting_confirmation",
                "created_turn": session.get("turn", 0),
                "source": "scenario_agent",
            }
            session["pending_action"] = pending_action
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
        return {
            "action_name": "change_seat",
            "action": "change_seat",
            "order_id": order_id,
            "target_seat": target_seat,
            "status": "waiting_confirmation",
            "created_turn": current_turn,
            "expires_after_turns": 2,
            "source": source,
        }

    @staticmethod
    def _create_pending_action_for_cancel(order_id: str, source: str, current_turn: int) -> dict:
        return {
            "action_name": "cancel_order",
            "action": "cancel_order",
            "order_id": order_id,
            "target_seat": None,
            "status": "waiting_confirmation",
            "created_turn": current_turn,
            "expires_after_turns": 2,
            "source": source,
        }

    # ── Answer generation ─────────────────────────────────────────────────────

    async def _generate_answer(
        self, message, user_goal, scenario, intent_level, tool_results,
        policies_summary, seat_recommendation,
        blocked, warnings, needs_clarification, clarification_options,
        pending_confirmed, pending_rejected, merged_context=None,
        write_action_executed=None, post_write_verified=None,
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

            context_hint = ""
            if ctx_summary:
                context_hint = f"对话上下文（用于连续性，不要说'根据记忆'）: {ctx_summary}\n"
            # If we know the current order, tell LLM not to ask for it
            if merged_context and (merged_context.get("_scratchpad", {}).get("last_order_id") or merged_context.get("recent_order_id")):
                context_hint += "已知当前订单号，不要再次询问用户提供订单号。\n"

            user_content = (
                f"用户消息：{message}\n用户意图：{user_goal}\n场景：{scenario}\n"
                f"意图级别：{intent_level}\n工具结果：\n{results_json}\n"
                f"政策信息：\n{policies_summary}\n座位推荐：{rec_json}\n"
                f"被阻止操作：{', '.join(blocked) if blocked else '无'}\n"
                f"警告：{'; '.join(warnings) if warnings else '无'}\n"
                f"{context_hint}{write_note}"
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


def _detect_success_wording(answer: str) -> bool:
    """检测回答中是否声称操作成功。"""
    return bool(re.search(r'已成功|已换座|已更换|已取消|已退票|换座成功|取消成功', answer))


def _tool_summary(r: ToolResult) -> dict:
    return {"status": r.status, "data": r.data, "message": r.message}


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
