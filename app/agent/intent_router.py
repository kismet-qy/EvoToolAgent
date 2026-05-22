"""Intent Router — 将归一化后的输入路由到正确的执行分支。

路由决策树（从上到下优先级）:
1. pending_action → 确认/拒绝 pending action
2. unsupported → 告知暂不支持
3. knowledge_policy → 检索策略直接回答（fee/policy 纯问句）
4. simple_rule → 直接 DB 查询回答（状态查询）
5. policy_tool_answer → 订单 + 策略 + 工具 → 回答
6. clarification → 澄清缺信息
7. scenario_agent → 完整场景规划（多目标/偏好/条件）
"""

# ═══════════════════════════════════════════════════════════════════════════════
# 安全常量
# ═══════════════════════════════════════════════════════════════════════════════

STATE_CHANGING_TOOLS = {"cancel_order", "change_seat"}

# 不允许执行敏感工具的路由
READ_ONLY_ROUTES = {"knowledge_policy", "simple_rule", "policy_tool_answer", "clarification", "unsupported"}


# ═══════════════════════════════════════════════════════════════════════════════
# Main API
# ═══════════════════════════════════════════════════════════════════════════════

def route_intent(normalized: dict, session_state: dict | None = None) -> dict:
    """根据归一化输入确定执行路由。返回路由决策 dict。"""
    state = session_state or {}

    action_type = normalized.get("action_type", "unknown")
    domain = normalized.get("detected_domain", "unknown")
    is_confirmation = normalized.get("is_confirmation", False)
    is_execution_request = normalized.get("is_execution_request", False)
    is_fee_question = normalized.get("is_fee_question", False)
    is_policy_question = normalized.get("is_policy_question", False)
    is_complex = normalized.get("is_complex_multi_goal", False)
    intent_hint = normalized.get("intent_level_hint", "query_only")
    pending_action = state.get("pending_action")
    explicit_order_id = normalized.get("explicit_order_id")

    # ── 1. pending action: 用户确认或拒绝 ──
    if is_confirmation and pending_action:
        return _route_pending_action(pending_action, state)
    if pending_action and action_type == "confirmation":
        return _route_pending_action(pending_action, state)

    # 用户说了确认词但无 pending_action → clarification
    if _is_confirm_word(normalized.get("raw_text", "")) and not pending_action:
        return _route_clarification("用户使用了确认措辞，但当前没有等待确认的操作。请问您想执行什么操作？")

    # ── 2. unsupported 请求 ──
    if action_type == "unsupported" or domain in ("booking", "rebooking"):
        return _route_unsupported(domain, normalized)

    # ── 3. 纯费用/政策问句 → knowledge_policy ──
    if is_fee_question and not is_execution_request:
        # "换座位要多少钱" / "换座收费吗" → knowledge_policy
        return _route_knowledge_policy(normalized)
    if is_policy_question and not is_execution_request and not is_complex:
        # "退票规则是什么" → knowledge_policy
        return _route_knowledge_policy(normalized)

    # ── 4. 简单状态查询 → simple_rule ──
    if action_type == "status_query" and not is_complex:
        # "我的座位在哪" / "订单状态" / "航班几点飞"
        return _route_simple_rule(normalized)

    # ── 5. 可能性/偏好请求 → policy_tool_answer（查询 + 策略 + 推荐，不执行）──
    if action_type in ("possibility_inquiry", "preference_request") and not is_execution_request:
        # "能不能换靠窗" / "有没有靠窗" / "我这张票能退多少钱"
        if explicit_order_id or state.get("last_order_id"):
            return _route_policy_tool_answer(normalized, state)
        else:
            return _route_clarification("请提供订单号或相关订单信息。")

    # ── 6. 显式执行请求 → scenario_agent ──
    if is_execution_request and intent_hint == "execute":
        if explicit_order_id or state.get("last_order_id"):
            return _route_scenario_agent(normalized, state)
        else:
            return _route_clarification("请提供订单号以便执行操作。")

    # ── 7. 复杂多目标 → scenario_agent ──
    if is_complex:
        return _route_scenario_agent(normalized, state)

    # ── 8. fallback: 尝试 scenario_agent ──
    if explicit_order_id or state.get("last_order_id"):
        return _route_scenario_agent(normalized, state)
    return _route_clarification("请问您想查询哪个订单？可以提供订单号，如 order_001。")


# ═══════════════════════════════════════════════════════════════════════════════
# 路由工厂函数
# ═══════════════════════════════════════════════════════════════════════════════

def _route_pending_action(pending: dict, state: dict) -> dict:
    action = pending.get("action", "none")
    wf = "refund_cancel" if action == "cancel_order" else ("seat" if action == "change_seat" else "order_flight")
    return {
        "route": "pending_action",
        "workflow": wf,
        "reason": f"用户确认 pending action: {action}",
        "required_modules": ["order_resolver", "executor"],
        "forbidden_sensitive_tools": [],
        "should_call_agent": True,
        "force_intent_level": "execute",
        "sensitive_action": action,
    }


def _route_unsupported(domain: str, normalized: dict) -> dict:
    msg = normalized.get("raw_text", "")
    if domain == "booking":
        reason = "订票功能暂未实现。当前支持订单查询、退票咨询、座位查询与换座。如需订票，请访问官网或联系人工客服。"
    else:
        reason = "改签功能暂未实现。当前支持订单查询、退票咨询、座位查询与换座。如需改签，请访问官网或联系人工客服。"
    return {
        "route": "unsupported",
        "workflow": "unknown",
        "reason": reason,
        "required_modules": [],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": False,
        "fixed_answer": f"抱歉，{reason}",
    }


def _route_knowledge_policy(normalized: dict) -> dict:
    domain = normalized.get("detected_domain", "unknown")
    wf = "seat" if domain == "seat" else ("refund_cancel" if domain == "refund" else "order_flight")
    reason = f"费用/政策问句，检索策略直接回答（action_type={normalized.get('action_type')}）"
    return {
        "route": "knowledge_policy",
        "workflow": wf,
        "reason": reason,
        "required_modules": ["policy_retriever"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "query_only",
    }


def _route_simple_rule(normalized: dict) -> dict:
    domain = normalized.get("detected_domain", "unknown")
    wf = "seat" if domain == "seat" else ("refund_cancel" if domain == "refund" else "order_flight")
    return {
        "route": "simple_rule",
        "workflow": wf,
        "reason": f"简单状态查询（action_type={normalized.get('action_type')}）",
        "required_modules": ["order_resolver", "tool_registry"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "query_only",
    }


def _route_policy_tool_answer(normalized: dict, state: dict) -> dict:
    domain = normalized.get("detected_domain", "unknown")
    action = normalized.get("action_type", "")
    if domain == "seat":
        wf = "seat"
    elif domain == "refund":
        wf = "refund_cancel"
    elif "seat" in str(normalized.get("seat_preferences", {})) or _has_seat_kw(normalized.get("raw_text", "")):
        wf = "seat"
    elif _has_refund_kw(normalized.get("raw_text", "")):
        wf = "refund_cancel"
    else:
        wf = "order_flight"

    return {
        "route": "policy_tool_answer",
        "workflow": wf,
        "reason": f"可能性/偏好请求，查询工具+策略→回答，不执行敏感操作（action_type={action}）",
        "required_modules": ["order_resolver", "policy_retriever", "tool_registry"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "need_confirmation",
    }


def _route_scenario_agent(normalized: dict, state: dict) -> dict:
    domain = normalized.get("detected_domain", "unknown")
    if domain == "seat":
        wf = "seat"
    elif domain == "refund":
        wf = "refund_cancel"
    else:
        wf = "order_flight"
    return {
        "route": "scenario_agent",
        "workflow": wf,
        "reason": f"复杂/多目标请求，完整场景规划（detected_domain={domain}）",
        "required_modules": ["scenario_planner", "order_resolver", "policy_retriever", "tool_registry"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": None,  # 由 scenario_planner 决定
    }


def _route_clarification(reason: str) -> dict:
    return {
        "route": "clarification",
        "workflow": "unknown",
        "reason": reason,
        "required_modules": [],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": False,
        "fixed_answer": reason,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _is_confirm_word(msg: str) -> bool:
    return any(w in msg for w in ["确认", "确定", "好的", "行", "可以"])


def _has_seat_kw(msg: str) -> bool:
    return any(kw in msg for kw in ["座", "seat", "靠窗", "过道", "中间", "出口排", "换座", "换到"])


def _has_refund_kw(msg: str) -> bool:
    return any(kw in msg for kw in ["退款", "退票", "取消", "退", "不想要"])
