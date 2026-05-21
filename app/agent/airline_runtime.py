"""V2.0 航空客服 Runtime — 场景规划 + 订单解析 + 策略检索 + 工具执行 + 回答生成。

flow: message → plan_scenario → resolve_order → retrieve_policies → tools → answer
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
from app.knowledge.policy_retriever import retrieve_policies, get_policy_summary

# ═══════════════════════════════════════════════════════════════════════════════
# In-memory session store（demo 用，生产应换 Redis/DB）
# ═══════════════════════════════════════════════════════════════════════════════

_SESSIONS: dict[str, dict] = {}


def _get_or_create_session(session_id: str | None, user_id: str) -> tuple[str, dict]:
    sid = session_id or f"session_{uuid.uuid4().hex[:8]}"
    if sid not in _SESSIONS:
        _SESSIONS[sid] = {
            "session_id": sid,
            "user_id": user_id,
            "last_order_id": None,
            "last_flight_id": None,
            "last_seat": None,
            "pending_action": None,
            "last_scenario": None,
            "last_intent_level": None,
            "turn": 0,
        }
    return sid, _SESSIONS[sid]


def _session_summary(state: dict) -> dict:
    return {
        "session_id": state["session_id"],
        "user_id": state["user_id"],
        "last_order_id": state["last_order_id"],
        "last_flight_id": state["last_flight_id"],
        "last_seat": state["last_seat"],
        "pending_action": state["pending_action"],
        "last_scenario": state["last_scenario"],
        "turn": state["turn"],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# LLM Prompts
# ═══════════════════════════════════════════════════════════════════════════════

ANSWER_SYSTEM = """你是专业航空公司客服助手。根据以下信息生成自然、友好、专业的中文回复。

规则：
- query_only: 基于工具结果和政策直接回答，清晰完整。不要画蛇添足。
- need_confirmation: 给出信息后，主动询问用户是否确认执行操作。
  如果是换座推荐，说"推荐您换到 {recommended_seat}，请问需要我帮您换吗？"
  如果是退票咨询，说"请问您确认要取消这个订单吗？"
- execute: 告知用户操作结果，成功或失败及原因。
- 结合政策内容解释规则（如为什么不能选出口排、为什么不给退款等）。
- 金额带"元"单位，时间用中文格式。
- 引用政策时用自然语言，不要说"根据政策第X条"。"""


# ═══════════════════════════════════════════════════════════════════════════════
# Runtime
# ═══════════════════════════════════════════════════════════════════════════════

class AirlineCustomerServiceRuntime:
    """V2.0 航空客服 Runtime。

    每条 handle_message 调用：
    1. 场景规划 (scenario_planner)
    2. 订单引用解析 (order_resolver)
    3. 策略检索 (policy_retriever)
    4. 确定性工具执行
    5. 敏感工具执行（如有且条件满足）
    6. LLM 生成客服回答
    7. 更新会话状态
    """

    async def handle_message(
        self, message: str, session_state: dict | None = None
    ) -> dict:
        state = session_state or {}
        session_id = state.get("session_id", "")
        user_id = state.get("user_id", "user_001")

        # 获取或创建 session
        sid, session = _get_or_create_session(session_id, user_id)
        session["turn"] += 1

        initial_state_id = state.get("initial_state_id", "success_active_refundable")

        # ── 1. 场景规划 ──
        plan = await plan_scenario(message, session)
        scenario = plan.get("scenario", "general_query")
        workflow = plan.get("workflow", "order_flight")
        intent_level = plan.get("intent_level", "query_only")
        user_goal = plan.get("user_goal", message)
        sensitive_action = plan.get("sensitive_action", "none")
        requires_confirmation = plan.get("requires_confirmation", False)
        seat_preferences = plan.get("seat_preferences", {})
        target_seat = plan.get("target_seat")
        pending_confirmed = plan.get("_pending_confirmed", False)
        pending_rejected = plan.get("_pending_rejected", False)
        pending_action_data = plan.get("_pending_action", session.get("pending_action"))

        # ── 2. 在独立 DB 会话中执行 ──
        async with async_session() as db:
            await seed_database(db, initial_state_id)

            # 2a. 订单引用解析
            order_resolution = await resolve_order_reference(message, session, db)
            resolved_order_id = order_resolution.get("order_id")
            needs_clarification = order_resolution.get("needs_clarification", False)
            clarification_options = order_resolution.get("clarification_options")

            if resolved_order_id:
                session["last_order_id"] = resolved_order_id

            # 2b. 策略检索
            policies = retrieve_policies(message, scenario, workflow)
            policies_used = [p["name"] for p in policies]
            policy_summary = get_policy_summary(policies)

            # 2c. 工具执行
            tools_executed: list[str] = []
            tools_blocked: list[str] = []
            tool_results: dict[str, dict] = {}
            known_warnings: list[str] = []

            if not needs_clarification:
                # 只读工具
                executed, results, flight_id = await self._execute_read_only_tools(
                    db, workflow, resolved_order_id
                )
                tools_executed.extend(executed)
                tool_results.update(results)

                if flight_id:
                    session["last_flight_id"] = flight_id

                # 当前座位信息
                order_info = tool_results.get("get_order_info", {})
                if order_info.get("status") == "ok" and order_info.get("data"):
                    session["last_seat"] = order_info["data"].get("current_seat")

                # 座位偏好分析
                if workflow == "seat" and "get_seat_map" in results:
                    seat_data = results["get_seat_map"].get("data", {}) if results["get_seat_map"]["status"] == "ok" else {}
                    recommendation = _analyze_seat_preferences(
                        seat_data, seat_preferences, session.get("last_seat")
                    )
                    if recommendation:
                        tool_results["_seat_recommendation"] = recommendation
                        if not target_seat:
                            target_seat = recommendation.get("recommended_seat")

                # 敏感工具执行
                if plan.get("_pending_confirmed") and pending_action_data:
                    sensitive_action = pending_action_data.get("action", "none")
                    target_seat = pending_action_data.get("target_seat") or target_seat
                    intent_level = "execute"

                s_exec, s_blocked, s_warnings, s_results = await self._execute_sensitive_tools(
                    db, workflow, intent_level, resolved_order_id, target_seat
                )
                tools_executed.extend(s_exec)
                tools_blocked.extend(s_blocked)
                known_warnings.extend(s_warnings)
                tool_results.update(s_results)

            # need_confirmation 提示
            if requires_confirmation and intent_level == "need_confirmation" and not pending_confirmed:
                if workflow == "refund_cancel":
                    known_warnings.append("用户表达了取消意愿但未确认，需提示确认后才能执行")
                elif workflow == "seat":
                    known_warnings.append("用户表达了换座意愿但未确认，需提示确认后才能执行")

        # ── 3. 清理 tool_results ──
        seat_recommendation = tool_results.pop("_seat_recommendation", None)
        clean_tool_results = {k: v for k, v in tool_results.items() if not k.startswith("_")}

        # ── 4. 设置 pending_action ──
        pending_action = None
        if requires_confirmation and intent_level == "need_confirmation" and not pending_confirmed and not pending_rejected:
            pending_action = {
                "action": sensitive_action if sensitive_action != "none" else (
                    "cancel_order" if workflow == "refund_cancel" else (
                        "change_seat" if workflow == "seat" else "none"
                    )
                ),
                "order_id": resolved_order_id,
                "target_seat": target_seat,
                "seat_preferences": seat_preferences,
                "scenario": scenario,
            }
            session["pending_action"] = pending_action
        elif pending_confirmed or (intent_level == "execute" and sensitive_action in tools_executed):
            session["pending_action"] = None
            pending_action = None
        elif pending_rejected:
            session["pending_action"] = None
            pending_action = None
        else:
            pending_action = session.get("pending_action")

        # 更新 session
        session["last_scenario"] = scenario
        session["last_intent_level"] = intent_level

        # ── 5. LLM 生成回答 ──
        answer = await self._generate_answer(
            message=message,
            user_goal=user_goal,
            scenario=scenario,
            intent_level=intent_level,
            tool_results=clean_tool_results,
            policies_summary=policy_summary,
            seat_recommendation=seat_recommendation,
            blocked=tools_blocked,
            warnings=known_warnings,
            needs_clarification=needs_clarification,
            clarification_options=clarification_options,
            pending_confirmed=pending_confirmed,
            pending_rejected=pending_rejected,
        )

        session_summary = _session_summary(session)

        return {
            "answer": answer,
            "session_id": sid,
            "scenario": scenario,
            "workflow": workflow,
            "intent_level": intent_level,
            "resolved_order_id": resolved_order_id,
            "policies_used": policies_used,
            "tools_executed": tools_executed,
            "tools_blocked": tools_blocked,
            "pending_action": pending_action,
            "session_state_summary": session_summary,
            "needs_clarification": needs_clarification,
            "clarification_options": clarification_options,
        }

    # ── 只读工具 ──────────────────────────────────────────────────────────────

    async def _execute_read_only_tools(
        self, db: AsyncSession, workflow: str, order_id: str | None
    ) -> tuple[list[str], dict[str, dict], str | None]:
        executed: list[str] = []
        results: dict[str, dict] = {}
        flight_id: str | None = None

        if not order_id:
            return executed, results, flight_id

        # Step 1: get_order_info
        tool = TOOL_REGISTRY.get("get_order_info")
        if tool:
            r = await tool.execute(db, order_id=order_id)
            executed.append("get_order_info")
            results["get_order_info"] = _tool_summary(r)
            if r.status == "ok" and r.data:
                flight_id = r.data.get("flight_id")

        # Step 2: get_flight_info
        if flight_id:
            tool = TOOL_REGISTRY.get("get_flight_info")
            if tool:
                r = await tool.execute(db, flight_id=flight_id)
                executed.append("get_flight_info")
                results["get_flight_info"] = _tool_summary(r)

        # Step 3: calculate_refund
        if workflow == "refund_cancel":
            tool = TOOL_REGISTRY.get("calculate_refund")
            if tool:
                r = await tool.execute(db, order_id=order_id)
                executed.append("calculate_refund")
                results["calculate_refund"] = _tool_summary(r)

        # Step 4: get_seat_map
        if workflow == "seat":
            tool = TOOL_REGISTRY.get("get_seat_map")
            if tool:
                r = await tool.execute(db, order_id=order_id)
                executed.append("get_seat_map")
                results["get_seat_map"] = _tool_summary(r)

        return executed, results, flight_id

    # ── 敏感工具 ──────────────────────────────────────────────────────────────

    async def _execute_sensitive_tools(
        self, db, workflow, intent_level, order_id, target_seat,
    ) -> tuple[list[str], list[str], list[str], dict[str, dict]]:
        executed, blocked, warnings, results = [], [], [], {}

        if workflow == "refund_cancel" and intent_level == "execute" and order_id:
            r = await executor_execute_tool(
                db, "cancel_order",
                {"order_id": order_id, "confirm": True},
                intent_level=intent_level,
            )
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
            r = await executor_execute_tool(
                db, "change_seat",
                {"order_id": order_id, "target_seat": target_seat},
                intent_level=intent_level,
            )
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
        self, message, user_goal, scenario, intent_level,
        tool_results, policies_summary, seat_recommendation,
        blocked, warnings, needs_clarification, clarification_options,
        pending_confirmed, pending_rejected,
    ) -> str:
        results_json = json.dumps(tool_results, ensure_ascii=False, indent=2)
        rec_json = json.dumps(seat_recommendation, ensure_ascii=False) if seat_recommendation else "无"

        if needs_clarification:
            opts = clarification_options or []
            opts_text = "\n".join(f"- {o.get('label', o.get('order_id', ''))} (订单号: {o.get('order_id', '')})" for o in opts)
            user_content = (
                f"用户消息：{message}\n"
                f"用户有多个订单，需要澄清。候选订单：\n{opts_text}\n"
                f"请友好地请用户指明是哪个订单。"
            )
        elif pending_rejected:
            user_content = (
                f"用户消息：{message}\n"
                f"用户拒绝了之前的操作建议。用友好的语气确认已知悉，表示随时可以再次咨询。"
            )
        else:
            user_content = (
                f"用户消息：{message}\n"
                f"用户意图：{user_goal}\n"
                f"场景：{scenario}\n"
                f"意图级别：{intent_level}\n"
                f"工具结果：\n{results_json}\n"
                f"政策信息：\n{policies_summary}\n"
                f"座位推荐：{rec_json}\n"
                f"被阻止操作：{', '.join(blocked) if blocked else '无'}\n"
                f"警告：{'; '.join(warnings) if warnings else '无'}\n"
                f"{'用户已确认执行操作，告知结果。' if pending_confirmed else ''}"
            )

        try:
            response = await chat_completion(
                messages=[
                    {"role": "system", "content": ANSWER_SYSTEM},
                    {"role": "user", "content": user_content},
                ],
                temperature=0.5,
                max_tokens=600,
            )
            return response.strip()
        except Exception:
            return self._fallback_answer(tool_results, intent_level, blocked, warnings, needs_clarification)

    @staticmethod
    def _fallback_answer(tool_results, intent_level, blocked, warnings, needs_clarification=False) -> str:
        if needs_clarification:
            return "您有多个订单，请问您想查询哪一个呢？请告诉我具体的订单号。"
        parts = []
        for name, tr in tool_results.items():
            if tr.get("status") == "ok" and tr.get("data"):
                parts.append(f"{name}: {json.dumps(tr['data'], ensure_ascii=False)}")
            elif tr.get("message"):
                parts.append(f"{name}: {tr['message']}")
        body = "；".join(parts) if parts else "已为您查询相关信息。"
        if blocked:
            body += f"。以下操作被阻止：{', '.join(blocked)}"
        if warnings:
            body += f"。提示：{'; '.join(warnings)}"
        if intent_level == "need_confirmation":
            body += "。请问您确认要执行此操作吗？"
        return body


# ═══════════════════════════════════════════════════════════════════════════════
# helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _tool_summary(r: ToolResult) -> dict:
    return {"status": r.status, "data": r.data, "message": r.message}


def _analyze_seat_preferences(
    seat_data: dict,
    preferences: dict,
    current_seat: str | None,
) -> dict | None:
    """分析座位图，根据偏好推荐座位。"""
    if not seat_data:
        return None

    seats = seat_data.get("seats", [])
    current_seat_no = seat_data.get("current_seat", current_seat)

    prefer_window = preferences.get("prefer_window", False)
    prefer_aisle = preferences.get("prefer_aisle", False)
    avoid_middle = preferences.get("avoid_middle", False)

    # 判断当前座位属性
    current_info = None
    available_preferred: list[dict] = []

    for s in seats:
        sno = s.get("seat_no", "")
        is_window = s.get("is_window", False)
        is_aisle = s.get("is_aisle", False)
        is_middle = not is_window and not is_aisle
        status = s.get("status", "")

        if sno == current_seat_no:
            current_info = {"seat_no": sno, "is_window": is_window, "is_aisle": is_aisle, "is_middle": is_middle, "cabin_class": s.get("cabin_class", ""), "is_exit_row": s.get("is_exit_row", False)}

        if status == "available":
            preferred = False
            if prefer_window and is_window:
                preferred = True
            elif prefer_aisle and is_aisle:
                preferred = True
            elif avoid_middle and not is_middle:
                preferred = True

            if preferred or (prefer_window and is_window) or (prefer_aisle and is_aisle):
                available_preferred.append(sno)

            if not preferred and avoid_middle and is_middle:
                pass  # skip middle

    recommendation = None
    if available_preferred:
        recommendation = available_preferred[0]  # 取第一个匹配的

    return {
        "current_seat": current_info,
        "available_preferred_seats": available_preferred[:5],
        "recommended_seat": recommendation,
        "total_available": sum(1 for s in seats if s.get("status") == "available"),
    }
