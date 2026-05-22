"""V2.0.3 航空客服 Runtime — Mem0 记忆 + 输入归一化 + 意图路由 + 安全分发 + 策略检索 + 工具执行 + 回答生成。

flow: message → build_memory → normalize → route → dispatch(route) → answer → store_memory
"""

import json
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.llm import chat_completion
from app.storage.database import async_session
from app.storage.seed import seed_database
from app.tools.base import TOOL_REGISTRY, ToolResult

# 触发工具注册
from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool  # noqa: F401, E402

from app.agent.executor import execute_tool as executor_execute_tool
from app.agent.scenario_planner import plan_scenario
from app.agent.order_resolver import resolve_order_reference
from app.agent.input_normalizer import normalize_user_input
from app.agent.intent_router import route_intent, READ_ONLY_ROUTES, STATE_CHANGING_TOOLS
from app.knowledge.policy_retriever import retrieve_policies, get_policy_summary
from app.memory.mem0_adapter import Mem0MemoryAdapter
from app.core.config import settings as app_settings

# ═══════════════════════════════════════════════════════════════════════════════
# In-memory session store + Mem0 adapter (lazy init)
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
            "pending_action": None, "last_scenario": None,
            "last_intent_level": None, "last_route": None, "turn": 0,
            "last_recommended_seat": None, "last_seat_options_summary": None,
            "last_refund_summary": None, "last_unsupported_capability": None,
        }
    return sid, _SESSIONS[sid]


def _session_summary(state: dict) -> dict:
    return {
        "session_id": state["session_id"], "user_id": state["user_id"],
        "last_order_id": state["last_order_id"], "last_flight_id": state["last_flight_id"],
        "last_seat": state["last_seat"], "pending_action": state["pending_action"],
        "last_scenario": state["last_scenario"], "last_route": state["last_route"],
        "turn": state["turn"],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# LLM Prompts
# ═══════════════════════════════════════════════════════════════════════════════

ANSWER_SYSTEM = """你是专业航空公司客服助手。生成自然、友好、专业的中文回复。

规则：
- query_only: 基于工具结果和政策直接回答，清晰完整。
- need_confirmation: 给出信息后，主动询问用户是否确认。
- execute: 仅在工具结果确认操作已成功执行时告知用户操作结果。
- 金额带"元"单位。时间用中文格式。
- 如果提供记忆摘要，用它保持对话连续性，但不显式说"根据记忆"。
- **关键**: cancel_order/change_seat 未在 tools_executed 中，绝对不能声称已取消/已换座。
- **关键**: 操作被阻止或未执行，必须说明操作没有执行并解释原因。"""


# ═══════════════════════════════════════════════════════════════════════════════
# Runtime
# ═══════════════════════════════════════════════════════════════════════════════

class AirlineCustomerServiceRuntime:
    """V2.0.3 航空客服 Runtime — Mem0 memory + intake routing + safe dispatch."""

    async def handle_message(
        self, message: str, session_state: dict | None = None
    ) -> dict:
        state = session_state or {}
        session_id = state.get("session_id", "")
        user_id = state.get("user_id", "user_001")
        initial_state_id = state.get("initial_state_id", "success_active_refundable")

        sid, session = _get_or_create_session(session_id, user_id)
        session["turn"] += 1

        # ═══════════════════════════════════════════════════════════════════════
        # Step 0: Mem0 记忆检索
        # ═══════════════════════════════════════════════════════════════════════
        mem0 = _get_mem0()
        memory_context = mem0.build_memory_context(user_id, sid, message)
        memory_available = mem0.is_available()

        # ═══════════════════════════════════════════════════════════════════════
        # Step 1: 输入归一化（含 memory_context）
        # ═══════════════════════════════════════════════════════════════════════
        normalized = normalize_user_input(message, session, memory_context)

        # ═══════════════════════════════════════════════════════════════════════
        # Step 2: 意图路由（含 memory_context）
        # ═══════════════════════════════════════════════════════════════════════
        route = route_intent(normalized, session, memory_context)
        route_name = route["route"]
        memory_used_for_routing = route.get("memory_used_for_routing", False)

        # ═══════════════════════════════════════════════════════════════════════
        # Step 3: 分发执行（含 memory_context）
        # ═══════════════════════════════════════════════════════════════════════
        result = await self._dispatch(message, normalized, route, session, initial_state_id, memory_context)

        # ═══════════════════════════════════════════════════════════════════════
        # Step 4: Mem0 记忆写入
        # ═══════════════════════════════════════════════════════════════════════
        if mem0.is_available():
            try:
                # Turn
                mem0.add_turn(user_id, sid, message, result.get("answer", ""), metadata={
                    "route": route_name, "workflow": result.get("workflow", ""),
                    "action_type": normalized.get("action_type", ""),
                })
                # Structured events
                self._store_memory_events(mem0, user_id, sid, normalized, route, result, session)
            except Exception:
                pass

        # ═══════════════════════════════════════════════════════════════════════
        # Step 5: 构建响应
        # ═══════════════════════════════════════════════════════════════════════
        session["last_route"] = route_name
        session_summary = _session_summary(session)

        memory_used_for_order = result.get("memory_used_for_order", False)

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
            "pending_action": result.get("pending_action"),
            "write_action_executed": result.get("write_action_executed", False),
            "session_state_summary": session_summary,
            "needs_clarification": result.get("needs_clarification", False),
            "clarification_options": result.get("clarification_options"),
            "normalized_input": normalized,
            "intent_route": route,
            "grounded_state_summary": result.get("grounded_state_summary", {}),
            # V2.0.3 memory fields
            "memory_available": memory_available,
            "memory_hits_count": memory_context.get("memory_hits_count", 0),
            "memory_used_for_routing": memory_used_for_routing,
            "memory_used_for_order_resolution": memory_used_for_order,
            "memory_context": memory_context,
        }

    # ── Mem0 event storage ────────────────────────────────────────────────────

    def _store_memory_events(self, mem0, user_id, sid, normalized, route, result, session):
        """存储结构化事件到 Mem0。"""
        route_name = route["route"]
        resolved_id = result.get("resolved_order_id")
        workflow = result.get("workflow", "")
        tools_executed = result.get("tools_executed", [])
        tools_blocked = result.get("tools_blocked", [])
        pending = result.get("pending_action")
        write_executed = result.get("write_action_executed", False)

        # Order resolved
        if resolved_id:
            flight_id = session.get("last_flight_id")
            mem0.add_event(user_id, sid, {
                "event_type": "order_resolved",
                "summary": f"订单 {resolved_id} 已解析" + (f"，航班 {flight_id}" if flight_id else ""),
                "order_id": resolved_id, "flight_id": flight_id,
                "workflow": workflow,
            })

        # Seat options shown
        if "get_seat_map" in tools_executed:
            rec_seat = session.get("last_recommended_seat")
            summary = "座位图已查询"
            if rec_seat:
                summary += f"，推荐 {rec_seat}"
            mem0.add_event(user_id, sid, {
                "event_type": "seat_options_shown",
                "summary": summary,
                "order_id": resolved_id, "workflow": "seat",
                "recommended_seat": rec_seat,
                "seat_preferences": normalized.get("seat_preferences"),
            })

        # Refund calculated
        if "calculate_refund" in tools_executed:
            mem0.add_event(user_id, sid, {
                "event_type": "refund_calculated",
                "summary": f"退款已计算 (订单 {resolved_id})",
                "order_id": resolved_id, "workflow": "refund_cancel",
            })

        # Policies retrieved
        policies = result.get("policies_used", [])
        for ptype in policies:
            mem0.add_event(user_id, sid, {
                "event_type": "policy_retrieved",
                "summary": f"策略已检索: {ptype}",
                "policy_type": ptype,
            })

        # Pending action
        if pending:
            mem0.add_event(user_id, sid, {
                "event_type": "pending_action_created",
                "summary": f"待确认: {pending.get('action', '')} (订单 {pending.get('order_id', '')})",
                "order_id": pending.get("order_id"),
                "workflow": workflow,
            })

        # Sensitive tool executed
        if any(t in tools_executed for t in STATE_CHANGING_TOOLS):
            mem0.add_event(user_id, sid, {
                "event_type": "sensitive_tool_executed",
                "summary": f"敏感操作已执行: {', '.join(t for t in tools_executed if t in STATE_CHANGING_TOOLS)}",
                "order_id": resolved_id, "workflow": workflow,
            })

        # Sensitive tool blocked
        if tools_blocked:
            mem0.add_event(user_id, sid, {
                "event_type": "sensitive_tool_blocked",
                "summary": f"敏感操作被阻止: {', '.join(tools_blocked)}",
                "order_id": resolved_id, "workflow": workflow,
            })

        # Unsupported capability
        cap = normalized.get("capability_required")
        if cap and not normalized.get("capability_supported", True):
            mem0.add_event(user_id, sid, {
                "event_type": "unsupported_capability",
                "summary": f"不支持的能力: {cap}",
                "capability": cap, "workflow": workflow,
            })

    # ── 分发器 ─────────────────────────────────────────────────────────────────

    async def _dispatch(
        self, message: str, normalized: dict, route: dict, session: dict,
        initial_state_id: str, memory_context: dict,
    ) -> dict:
        route_name = route["route"]
        force_intent = route.get("force_intent_level")

        async with async_session() as db:
            await seed_database(db, initial_state_id)

            if route_name == "unsupported":
                return self._dispatch_result(
                    answer=route.get("fixed_answer", "抱歉，该功能暂未实现。"),
                    workflow=route.get("workflow", "unknown"), intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="unsupported",
                )

            if route_name == "unsupported_with_context":
                return await self._dispatch_unsupported_with_context(message, normalized, route, session, db, memory_context)

            if route_name == "clarification":
                return self._dispatch_result(
                    answer=route.get("fixed_answer", "请提供更多信息。"),
                    workflow="unknown", intent_level="query_only",
                    tools_executed=[], tools_blocked=[], scenario="clarification",
                    needs_clarification=True,
                )

            if route_name == "pending_action":
                return await self._dispatch_pending_action(message, normalized, route, session, db, memory_context)

            if route_name == "knowledge_policy":
                return await self._dispatch_knowledge_policy(message, normalized, route, session, db, memory_context)

            if route_name == "simple_rule":
                return await self._dispatch_simple_rule(message, normalized, route, session, db, memory_context)

            if route_name == "policy_tool_answer":
                return await self._dispatch_policy_tool_answer(message, normalized, route, session, db, memory_context)

            return await self._dispatch_scenario_agent(message, normalized, route, session, db, force_intent, memory_context)

    # ── 分发: unsupported_with_context ─────────────────────────────────────────

    async def _dispatch_unsupported_with_context(
        self, message, normalized, route, session, db, memory_context,
    ):
        cap = route.get("capability_required", "未知")
        # Try to resolve order for context
        resolution = await resolve_order_reference(message, session, db, memory_context)
        resolved_id = resolution.get("order_id")
        mem_used = resolution.get("memory_used", False)

        answer = route.get("fixed_answer", f"抱歉，{cap} 功能暂未实现。")
        # If we have order context, enrich the answer
        if resolved_id:
            session["last_order_id"] = resolved_id
            answer = await self._generate_answer(
                message=message,
                user_goal=f"询问 {cap}",
                scenario="unsupported_capability",
                intent_level="query_only",
                tool_results={},
                policies_summary="",
                seat_recommendation=None,
                blocked=[], warnings=[f"能力 {cap} 暂不支持"],
                needs_clarification=False, clarification_options=None,
                pending_confirmed=False, pending_rejected=False,
                memory_context=memory_context,
            )

        session["last_unsupported_capability"] = cap

        return self._dispatch_result(
            answer=answer, workflow="seat", intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="unsupported_capability",
            resolved_order_id=resolved_id, policies_used=[],
            write_action_executed=False,
            memory_used_for_order=mem_used,
            grounded_state_summary={"unsupported_capability": cap},
        )

    # ── 分发: pending_action ───────────────────────────────────────────────────

    async def _dispatch_pending_action(
        self, message, normalized, route, session, db, memory_context,
    ):
        pending = session.get("pending_action", {})
        action = pending.get("action", "none")
        order_id = pending.get("order_id")
        target_seat = pending.get("target_seat")

        resolution = await resolve_order_reference(message, session, db, memory_context)
        resolved_id = resolution.get("order_id") or order_id
        mem_used = resolution.get("memory_used", False)
        if resolved_id:
            session["last_order_id"] = resolved_id

        wf = "refund_cancel" if action == "cancel_order" else "seat"
        executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
        if flight_id:
            session["last_flight_id"] = flight_id

        if wf == "seat" and "get_seat_map" in dict(results):
            seat_data = results.get("get_seat_map", {}).get("data", {})
            rec = _analyze_seat_preferences(seat_data, pending.get("seat_preferences", {}), session.get("last_seat"))
            if rec:
                results["_seat_recommendation"] = rec
                if not target_seat:
                    target_seat = rec.get("recommended_seat")
                session["last_recommended_seat"] = target_seat

        s_exec, s_blocked, s_warnings, s_results = await self._execute_sensitive_tools(
            db, wf, "execute", resolved_id, target_seat)
        executed.extend(s_exec)
        blocked, warnings = s_blocked, s_warnings
        for k, v in s_results.items():
            results[k] = v

        write_executed = bool(s_exec)
        if write_executed:
            session["pending_action"] = None
            pending_update = None
        else:
            pending_update = session.get("pending_action")

        policies = retrieve_policies(message, pending.get("scenario", ""), wf)
        policy_summary = get_policy_summary(policies)
        clean_results = {k: v for k, v in results.items() if not k.startswith("_")}
        seat_rec = results.pop("_seat_recommendation", None)
        intent_label = "execute" if write_executed else "query_only"

        answer = await self._generate_answer(
            message=message, user_goal=f"执行 {action}",
            scenario=pending.get("scenario", "general_query"),
            intent_level=intent_label, tool_results=clean_results,
            policies_summary=policy_summary, seat_recommendation=seat_rec,
            blocked=blocked, warnings=warnings,
            needs_clarification=False, clarification_options=None,
            pending_confirmed=write_executed, pending_rejected=False,
            memory_context=memory_context,
        )

        session["pending_action"] = pending_update
        session["last_scenario"] = pending.get("scenario")

        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level=intent_label,
            tools_executed=executed, tools_blocked=blocked,
            scenario=pending.get("scenario", "general_query"),
            resolved_order_id=resolved_id,
            policies_used=[p["policy_type"] for p in policies],
            pending_action=pending_update,
            write_action_executed=write_executed,
            memory_used_for_order=mem_used,
            grounded_state_summary={"pending_action_cleared": write_executed},
        )

    # ── 分发: knowledge_policy ─────────────────────────────────────────────────

    async def _dispatch_knowledge_policy(
        self, message, normalized, route, session, db, memory_context,
    ):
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
            memory_context=memory_context,
        )

        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="policy_inquiry",
            policies_used=[p["policy_type"] for p in policies],
            pending_action=session.get("pending_action"),
            write_action_executed=False,
        )

    # ── 分发: simple_rule ─────────────────────────────────────────────────────

    async def _dispatch_simple_rule(
        self, message, normalized, route, session, db, memory_context,
    ):
        wf = route.get("workflow", "order_flight")
        resolution = await resolve_order_reference(message, session, db, memory_context)
        resolved_id = resolution.get("order_id")
        mem_used = resolution.get("memory_used", False)

        if not resolved_id:
            return self._dispatch_result(
                answer=resolution.get("reason", "无法确定订单。请提供订单号如 order_001。"),
                workflow=wf, intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="simple_query",
                needs_clarification=resolution.get("needs_clarification", False),
                clarification_options=resolution.get("clarification_options"),
                memory_used_for_order=mem_used,
            )

        session["last_order_id"] = resolved_id
        executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
        if flight_id:
            session["last_flight_id"] = flight_id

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
            memory_context=memory_context,
        )

        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level="query_only",
            tools_executed=executed, tools_blocked=[], scenario="simple_query",
            resolved_order_id=resolved_id, policies_used=[],
            pending_action=session.get("pending_action"),
            write_action_executed=False, memory_used_for_order=mem_used,
        )

    # ── 分发: policy_tool_answer ───────────────────────────────────────────────

    async def _dispatch_policy_tool_answer(
        self, message, normalized, route, session, db, memory_context,
    ):
        wf = route.get("workflow", "order_flight")
        resolution = await resolve_order_reference(message, session, db, memory_context)
        resolved_id = resolution.get("order_id")
        mem_used = resolution.get("memory_used", False)

        if not resolved_id:
            return self._dispatch_result(
                answer=resolution.get("reason", "无法确定订单，请提供订单号。"),
                workflow=wf, intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="policy_tool_answer",
                needs_clarification=resolution.get("needs_clarification", False),
                clarification_options=resolution.get("clarification_options"),
                memory_used_for_order=mem_used,
            )

        session["last_order_id"] = resolved_id
        executed, results, flight_id = await self._execute_read_only_tools(db, wf, resolved_id)
        if flight_id:
            session["last_flight_id"] = flight_id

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
                session["last_seat_options_summary"] = f"可用优选座位: {', '.join(rec.get('available_preferred_seats', [])[:5])}"

        pending = None
        intent_label = "need_confirmation"
        if wf == "seat" and seat_rec and seat_rec.get("recommended_seat"):
            pending = {
                "action": "change_seat", "order_id": resolved_id,
                "target_seat": seat_rec.get("recommended_seat"),
                "seat_preferences": seat_prefs, "scenario": "seat_preference_change",
            }
        elif wf == "refund_cancel" and normalized.get("action_type") == "possibility_inquiry":
            pending = {
                "action": "cancel_order", "order_id": resolved_id,
                "target_seat": None, "seat_preferences": {},
                "scenario": "refund_advice",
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
            memory_context=memory_context,
        )

        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level=intent_label,
            tools_executed=executed, tools_blocked=[], scenario="policy_tool_answer",
            resolved_order_id=resolved_id,
            policies_used=[p["policy_type"] for p in policies],
            pending_action=pending, write_action_executed=False,
            memory_used_for_order=mem_used,
        )

    # ── 分发: scenario_agent ───────────────────────────────────────────────────

    async def _dispatch_scenario_agent(
        self, message, normalized, route, session, db,
        force_intent, memory_context,
    ):
        plan = await plan_scenario(message, session)
        scenario = plan.get("scenario", "general_query")
        wf = plan.get("workflow", route.get("workflow", "order_flight"))
        intent_level = force_intent or plan.get("intent_level", "query_only")
        user_goal = plan.get("user_goal", message)
        sensitive_action = plan.get("sensitive_action", "none")
        requires_confirmation = plan.get("requires_confirmation", False)
        seat_preferences = plan.get("seat_preferences", {})
        target_seat = plan.get("target_seat")
        pending_confirmed = plan.get("_pending_confirmed", False)
        pending_rejected = plan.get("_pending_rejected", False)
        pending_action_data = plan.get("_pending_action", session.get("pending_action"))

        resolution = await resolve_order_reference(message, session, db, memory_context)
        resolved_id = resolution.get("order_id")
        mem_used = resolution.get("memory_used", False)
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
            if wf == "refund_cancel":
                known_warnings.append("用户表达了取消意愿但未确认")
            elif wf == "seat":
                known_warnings.append("用户表达了换座意愿但未确认")

        seat_rec = tool_results.pop("_seat_recommendation", None)
        clean_results = {k: v for k, v in tool_results.items() if not k.startswith("_")}
        write_executed = any(t in tools_executed for t in STATE_CHANGING_TOOLS)

        pending_action = None
        if requires_confirmation and intent_level == "need_confirmation" and not pending_confirmed and not pending_rejected:
            pending_action = {
                "action": sensitive_action if sensitive_action != "none" else (
                    "cancel_order" if wf == "refund_cancel" else ("change_seat" if wf == "seat" else "none")
                ),
                "order_id": resolved_id, "target_seat": target_seat,
                "seat_preferences": seat_preferences, "scenario": scenario,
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
            memory_context=memory_context,
        )

        return self._dispatch_result(
            answer=answer, workflow=wf, intent_level=intent_level,
            tools_executed=tools_executed, tools_blocked=tools_blocked,
            scenario=scenario, resolved_order_id=resolved_id,
            policies_used=[p["policy_type"] for p in policies],
            pending_action=pending_action, write_action_executed=write_executed,
            needs_clarification=needs_clarification,
            clarification_options=resolution.get("clarification_options"),
            memory_used_for_order=mem_used,
        )

    # ── 只读工具 / 敏感工具 ────────────────────────────────────────────────────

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

    async def _execute_sensitive_tools(self, db, workflow, intent_level, order_id, target_seat):
        executed, blocked, warnings, results = [], [], [], {}
        if workflow == "refund_cancel" and intent_level == "execute" and order_id:
            r = await executor_execute_tool(db, "cancel_order", {"order_id": order_id, "confirm": True}, intent_level=intent_level)
            if r.blocked_by_intent:
                blocked.append("cancel_order")
                warnings.append(f"cancel_order 被阻止: {r.policy_reason}")
            elif r.policy_passed is False:
                blocked.append("cancel_order")
                warnings.append(f"cancel_order 策略失败: {r.policy_reason}")
            else:
                executed.append("cancel_order")
                results["cancel_order"] = _tool_summary(r.tool_result)
        if workflow == "seat" and intent_level == "execute" and order_id and target_seat:
            r = await executor_execute_tool(db, "change_seat", {"order_id": order_id, "target_seat": target_seat}, intent_level=intent_level)
            if r.blocked_by_intent:
                blocked.append("change_seat")
                warnings.append(f"change_seat 被阻止: {r.policy_reason}")
            elif r.policy_passed is False:
                blocked.append("change_seat")
                warnings.append(f"change_seat 策略失败: {r.policy_reason}")
            else:
                executed.append("change_seat")
                results["change_seat"] = _tool_summary(r.tool_result)
        return executed, blocked, warnings, results

    # ── 回答生成 ──────────────────────────────────────────────────────────────

    async def _generate_answer(
        self, message, user_goal, scenario, intent_level, tool_results,
        policies_summary, seat_recommendation,
        blocked, warnings, needs_clarification, clarification_options,
        pending_confirmed, pending_rejected, memory_context=None,
    ) -> str:
        results_json = json.dumps(tool_results, ensure_ascii=False, indent=2)
        rec_json = json.dumps(seat_recommendation, ensure_ascii=False) if seat_recommendation else "无"
        mem_summary = memory_context.get("memory_summary", "") if memory_context else ""

        if needs_clarification:
            opts = clarification_options or []
            opts_text = "\n".join(f"- {o.get('label', o.get('order_id', ''))}" for o in opts)
            user_content = f"用户消息：{message}\n用户有多个订单需澄清：\n{opts_text}\n请友好地请用户指明具体订单。"
        elif pending_rejected:
            user_content = f"用户消息：{message}\n用户拒绝了之前的操作建议。"
        else:
            write_note = ""
            if any(t in STATE_CHANGING_TOOLS for t in (tool_results or {})):
                write_note = "重要: 敏感操作已执行成功。请在回答中告知用户操作已成功。"
            elif blocked:
                write_note = f"重要: 以下操作被阻止或未执行: {', '.join(blocked)}。绝对不能声称这些操作已成功。"
            elif intent_level == "need_confirmation":
                write_note = "重要: 操作尚未执行，只是推荐/咨询。必须询问用户是否确认。"

            memory_hint = ""
            if mem_summary:
                memory_hint = f"对话记忆（用于保持连续性，不要显式说'根据记忆'）: {mem_summary}\n"

            user_content = (
                f"用户消息：{message}\n用户意图：{user_goal}\n场景：{scenario}\n"
                f"意图级别：{intent_level}\n工具结果：\n{results_json}\n"
                f"政策信息：\n{policies_summary}\n座位推荐：{rec_json}\n"
                f"被阻止操作：{', '.join(blocked) if blocked else '无'}\n"
                f"警告：{'; '.join(warnings) if warnings else '无'}\n"
                f"{memory_hint}{write_note}"
            )

        try:
            response = await chat_completion(
                messages=[{"role": "system", "content": ANSWER_SYSTEM}, {"role": "user", "content": user_content}],
                temperature=0.5, max_tokens=600,
            )
            return response.strip()
        except Exception:
            return self._fallback_answer(tool_results, intent_level, blocked, warnings, needs_clarification)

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

    # ── 结果构造 ──────────────────────────────────────────────────────────────

    @staticmethod
    def _dispatch_result(
        answer, workflow="order_flight", intent_level="query_only",
        tools_executed=None, tools_blocked=None, scenario="general_query",
        resolved_order_id=None, policies_used=None, pending_action=None,
        write_action_executed=False, needs_clarification=False,
        clarification_options=None, grounded_state_summary=None,
        memory_used_for_order=False,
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
            "memory_used_for_order": memory_used_for_order,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# helpers
# ═══════════════════════════════════════════════════════════════════════════════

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
