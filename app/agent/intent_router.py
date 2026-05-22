"""Intent Router — V2.0.3: 支持 memory_context 的意图路由。

路由决策树（从上到下优先级）:
1. pending_action → 确认/拒绝 pending action
2. unsupported / unsupported_with_context → 告知暂不支持
3. knowledge_policy → 检索策略直接回答
4. simple_rule → 直接 DB 查询回答
5. policy_tool_answer → 订单+策略+工具→回答（可继承 memory 上下文）
6. clarification → 澄清缺信息
7. scenario_agent → 完整场景规划
"""

STATE_CHANGING_TOOLS = {"cancel_order", "change_seat"}
READ_ONLY_ROUTES = {"knowledge_policy", "simple_rule", "policy_tool_answer", "clarification", "unsupported", "unsupported_with_context"}


def route_intent(
    normalized: dict,
    session_state: dict | None = None,
    memory_context: dict | None = None,
) -> dict:
    state = session_state or {}
    mem = memory_context or {}

    action_type = normalized.get("action_type", "unknown")
    domain = normalized.get("detected_domain", "unknown")
    is_confirmation = normalized.get("is_confirmation", False)
    is_execution_request = normalized.get("is_execution_request", False)
    is_fee_question = normalized.get("is_fee_question", False)
    is_policy_question = normalized.get("is_policy_question", False)
    is_complex = normalized.get("is_complex_multi_goal", False)
    is_followup = normalized.get("is_followup", False)
    intent_hint = normalized.get("intent_level_hint", "query_only")
    capability_required = normalized.get("capability_required")
    capability_supported = normalized.get("capability_supported", True)
    pending_action = state.get("pending_action")
    explicit_order_id = normalized.get("explicit_order_id")
    normalized_order_id = normalized.get("normalized_order_id")
    mem_order_id = mem.get("recent_order_id")

    effective_order_id = normalized_order_id or explicit_order_id or state.get("last_order_id") or mem_order_id

    # ── 1. pending action ──
    if is_confirmation and pending_action:
        return _route_pending_action(pending_action, state)
    if pending_action and action_type == "confirmation":
        return _route_pending_action(pending_action, state)

    if _is_confirm_word(normalized.get("raw_text", "")) and not pending_action:
        return _route_clarification("用户使用了确认措辞，但当前没有等待确认的操作。")

    # ── 2. unsupported（含升舱费用等）──
    if action_type == "unsupported" or domain in ("booking", "rebooking"):
        return _route_unsupported(domain, normalized, mem)
    if not capability_supported and capability_required:
        return _route_unsupported_with_context(capability_required, normalized, mem)

    # ── 3. 纯费用/政策问句 → knowledge_policy ──
    if is_fee_question and not is_execution_request:
        return _route_knowledge_policy(normalized, mem)
    if is_policy_question and not is_execution_request and not is_complex:
        return _route_knowledge_policy(normalized, mem)

    # ── 4. 简单状态查询 → simple_rule ──
    if action_type == "status_query" and not is_complex:
        return _route_simple_rule(normalized, mem)

    # ── 5. 可能性/偏好请求 → policy_tool_answer ──
    if action_type in ("possibility_inquiry", "preference_request") and not is_execution_request:
        if effective_order_id:
            return _route_policy_tool_answer(normalized, state, mem)
        elif is_followup and mem_order_id:
            return _route_policy_tool_answer(normalized, state, mem)
        elif is_followup and mem.get("recent_topic"):
            return _route_policy_tool_answer(normalized, state, mem)
        else:
            return _route_clarification("请提供订单号或相关订单信息。")

    # ── 6. followup 追问（"花钱吗"/"那推荐一个"/"升舱多少钱"）──
    if is_followup and not effective_order_id:
        if mem_order_id or mem.get("recent_topic"):
            # Memory provides context: route to policy_tool_answer or knowledge_policy
            if action_type == "fee_inquiry":
                return _route_knowledge_policy(normalized, mem)
            return _route_policy_tool_answer(normalized, state, mem)
    if is_followup and effective_order_id:
        if action_type in ("fee_inquiry", "policy_question"):
            return _route_knowledge_policy(normalized, mem)
        return _route_policy_tool_answer(normalized, state, mem)

    # ── 7. 显式执行请求 → scenario_agent ──
    if is_execution_request and intent_hint == "execute":
        if effective_order_id:
            return _route_scenario_agent(normalized, state, mem)
        else:
            return _route_clarification("请提供订单号以便执行操作。")

    # ── 8. 复杂多目标 → scenario_agent ──
    if is_complex:
        return _route_scenario_agent(normalized, state, mem)

    # ── 9. fallback ──
    if effective_order_id:
        return _route_scenario_agent(normalized, state, mem)
    return _route_clarification("请问您想查询哪个订单？可以提供订单号，如 order_001。")


# ═══════════════════════════════════════════════════════════════════════════════
# 路由工厂函数 (V2.0.3: 全部增加 memory_used_for_routing)
# ═══════════════════════════════════════════════════════════════════════════════

def _route_pending_action(pending, state):
    action = pending.get("action", "none")
    wf = "refund_cancel" if action == "cancel_order" else ("seat" if action == "change_seat" else "order_flight")
    return {
        "route": "pending_action", "workflow": wf,
        "reason": f"用户确认 pending action: {action}",
        "required_modules": ["order_resolver", "executor"],
        "forbidden_sensitive_tools": [],
        "should_call_agent": True,
        "force_intent_level": "execute",
        "sensitive_action": action,
        "memory_used_for_routing": False,
        "capability_required": None, "capability_supported": True,
    }


def _route_unsupported(domain, normalized, mem):
    if domain == "booking":
        reason = "订票功能暂未实现。当前支持订单查询、退票咨询、座位查询与换座。"
    else:
        reason = "改签功能暂未实现。当前支持订单查询、退票咨询、座位查询与换座。"
    return {
        "route": "unsupported", "workflow": "unknown",
        "reason": reason,
        "required_modules": [],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": False,
        "fixed_answer": f"抱歉，{reason}",
        "memory_used_for_routing": False,
        "capability_required": normalized.get("capability_required"),
        "capability_supported": False,
    }


def _route_unsupported_with_context(capability, normalized, mem):
    """不支持但携带上下文的能力请求（如升舱报价）。"""
    reason = f"{capability} 功能暂未实现。当前不支持计算升舱费用，因为缺少升级报价工具。"
    return {
        "route": "unsupported_with_context", "workflow": "seat",
        "reason": reason,
        "required_modules": [],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "query_only",
        "fixed_answer": f"抱歉，{reason}如需升舱请访问官网或联系人工客服。",
        "memory_used_for_routing": bool(mem.get("recent_order_id")),
        "capability_required": capability, "capability_supported": False,
    }


def _route_knowledge_policy(normalized, mem):
    domain = normalized.get("detected_domain", "unknown")
    wf = "seat" if domain == "seat" else ("refund_cancel" if domain == "refund" else "order_flight")
    mem_used = bool(mem.get("recent_topic"))
    return {
        "route": "knowledge_policy", "workflow": wf,
        "reason": f"费用/政策问句，检索策略直接回答（action_type={normalized.get('action_type')}，memory_used={mem_used}）",
        "required_modules": ["policy_retriever"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "query_only",
        "memory_used_for_routing": mem_used,
        "capability_required": normalized.get("capability_required"),
        "capability_supported": normalized.get("capability_supported", True),
    }


def _route_simple_rule(normalized, mem):
    domain = normalized.get("detected_domain", "unknown")
    wf = "seat" if domain == "seat" else ("refund_cancel" if domain == "refund" else "order_flight")
    return {
        "route": "simple_rule", "workflow": wf,
        "reason": f"简单状态查询（action_type={normalized.get('action_type')}）",
        "required_modules": ["order_resolver", "tool_registry"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "query_only",
        "memory_used_for_routing": False,
        "capability_required": None, "capability_supported": True,
    }


def _route_policy_tool_answer(normalized, state, mem):
    domain = normalized.get("detected_domain", "unknown")
    action = normalized.get("action_type", "")
    mem_used = bool(mem.get("recent_order_id") or mem.get("recent_topic"))

    if domain == "seat":
        wf = "seat"
    elif domain == "refund":
        wf = "refund_cancel"
    elif _has_seat_kw(normalized.get("raw_text", "")) or mem.get("recent_topic") == "seat":
        wf = "seat"
    elif _has_refund_kw(normalized.get("raw_text", "")) or mem.get("recent_topic") == "refund":
        wf = "refund_cancel"
    else:
        wf = "order_flight"

    return {
        "route": "policy_tool_answer", "workflow": wf,
        "reason": f"可能性/偏好请求，查询工具+策略→回答（action_type={action}，memory_used={mem_used}）",
        "required_modules": ["order_resolver", "policy_retriever", "tool_registry"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "need_confirmation",
        "memory_used_for_routing": mem_used,
        "capability_required": normalized.get("capability_required"),
        "capability_supported": normalized.get("capability_supported", True),
    }


def _route_scenario_agent(normalized, state, mem):
    domain = normalized.get("detected_domain", "unknown")
    if domain == "seat":
        wf = "seat"
    elif domain == "refund":
        wf = "refund_cancel"
    else:
        wf = "order_flight"
    return {
        "route": "scenario_agent", "workflow": wf,
        "reason": f"复杂/多目标请求，完整场景规划（detected_domain={domain}）",
        "required_modules": ["scenario_planner", "order_resolver", "policy_retriever", "tool_registry"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": None,
        "memory_used_for_routing": False,
        "capability_required": None, "capability_supported": True,
    }


def _route_clarification(reason):
    return {
        "route": "clarification", "workflow": "unknown",
        "reason": reason,
        "required_modules": [],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": False,
        "fixed_answer": reason,
        "memory_used_for_routing": False,
        "capability_required": None, "capability_supported": True,
    }


def _is_confirm_word(msg):
    return any(w in msg for w in ["确认", "确定", "好的", "行", "可以"])


def _has_seat_kw(msg):
    return any(kw in msg for kw in ["座", "seat", "靠窗", "过道", "中间", "出口排", "换座", "换到"])


def _has_refund_kw(msg):
    return any(kw in msg for kw in ["退款", "退票", "取消", "退", "不想要"])
