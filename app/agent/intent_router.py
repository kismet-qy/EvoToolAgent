"""Intent Router — V2.0.3.3: pending_action 最高优先级路由。

路由决策树:
0. confirmation detected → pending_action (if valid) or clarification (if no pending)
1. unsupported / unsupported_with_context
2. knowledge_policy
3. simple_rule
4. policy_tool_answer
5. clarification
6. scenario_agent
"""

STATE_CHANGING_TOOLS = {"cancel_order", "change_seat", "execute_upgrade"}
READ_ONLY_ROUTES = {"knowledge_policy", "simple_rule", "policy_tool_answer", "clarification", "unsupported", "unsupported_with_context"}

# 确认关键词（仅用多字词避免 "是"/"对"/"行" 误匹配正常句）
_CONFIRM_KEYWORDS = [
    "确认", "确定", "好的",
    "就这个", "就换这个", "就是这个", "就它",
    "那就换你推荐的", "那就推荐的那个", "换你推荐的",
    "换吧", "可以换吧", "那就换", "那换",
    "确认取消", "确定取消", "确认退", "确定退",
    "确认换到", "确定换到",
]


def _is_any_confirm(msg: str) -> bool:
    """检查消息是否包含确认关键词（仅多字词，不含单字 "是"/"对"/"行"/"可以"）。"""
    return any(kw in msg for kw in _CONFIRM_KEYWORDS)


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
    session_order_id = mem.get("session_last_order_id") or state.get("last_order_id")
    mem_order_id = mem.get("recent_order_id")
    session_topic = mem.get("session_last_topic") or mem.get("recent_topic")
    session_workflow = mem.get("session_last_workflow") or mem.get("recent_workflow")

    effective_order_id = normalized_order_id or explicit_order_id or session_order_id or mem_order_id
    execution_forbidden = normalized.get("execution_forbidden", False)

    # ═══════════════════════════════════════════════════════════════════════════
    # 0a. smalltalk — 直接友好回复，不调用任何工具
    # ═══════════════════════════════════════════════════════════════════════════
    if normalized.get("is_smalltalk"):
        return {
            "route": "smalltalk", "workflow": "unknown",
            "reason": "smalltalk greeting or chitchat",
            "required_modules": [],
            "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
            "should_call_agent": False,
            "force_intent_level": "query_only",
            "memory_used_for_routing": False,
            "capability_required": None, "capability_supported": True,
            "confirmation_state": "none",
            "pending_action_valid": None, "pending_action_expired": None,
            "router_branch": "smalltalk",
            "pending_action_exists": False,
        }

    # ═══════════════════════════════════════════════════════════════════════════
    # 0. 纯确认检测 —— 仅短消息 + 确认词，排除正常业务查询
    # ═══════════════════════════════════════════════════════════════════════════
    is_pure_confirmation = normalized.get("is_pure_confirmation", False)
    confirmation_reason = normalized.get("confirmation_reason", "")

    # 0pre: 否定/拒绝 + 有 pending → 清除 pending，不执行任何操作
    # 同时检查 raw text 和 normalized execution_forbidden（两个来源的拒绝判断取并集）
    is_rejection = (
        _is_any_rejection(normalized.get("raw_text", "")) or
        normalized.get("execution_forbidden", False)
    )
    if is_rejection and pending_action:
        state["pending_action"] = None
        state["confirmation_state"] = "none"
        return _route_clarification("好的，不执行此操作。如有需要请重新告诉我。")

    if is_pure_confirmation:
        if pending_action:
            from app.agent.session_state import is_pending_expired
            current_turn = state.get("current_user_turn", state.get("turn", 0))
            if is_pending_expired(pending_action, current_turn):
                return {
                    "route": "clarification", "workflow": "unknown",
                    "reason": "pending_action 已过期",
                    "required_modules": [],
                    "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
                    "should_call_agent": False,
                    "fixed_answer": "之前的操作已过期，请重新确认您要执行的操作。",
                    "confirmation_state": "expired",
                    "pending_action_valid": False, "pending_action_expired": True,
                    "router_branch": "pure_confirmation_expired",
                }
            return _route_pending_action(pending_action, state)
        else:
            return {
                "route": "clarification", "workflow": "unknown",
                "reason": "确认措辞但无等待确认的操作",
                "required_modules": [],
                "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
                "should_call_agent": False,
                "fixed_answer": "请问您想执行什么操作？目前没有等待确认的操作。",
                "confirmation_state": "none",
                "pending_action_valid": False, "pending_action_expired": False,
                "router_branch": "pure_confirmation_no_pending",
            }

    # ═══════════════════════════════════════════════════════════════════════════
    # 1. unsupported
    # ═══════════════════════════════════════════════════════════════════════════
    if action_type == "unsupported" or domain in ("booking", "rebooking"):
        return _route_unsupported(domain, normalized, mem)
    if not capability_supported and capability_required:
        return _route_unsupported_with_context(capability_required, normalized, mem)

    # ═══════════════════════════════════════════════════════════════════════════
    # 2. 纯费用/政策问句 → knowledge_policy（仅简单单目标）
    #    复杂/多目标 → scenario_agent（LLM 拆解用户需求）
    # ═══════════════════════════════════════════════════════════════════════════
    if is_fee_question and not is_execution_request and not is_complex:
        return _route_knowledge_policy(normalized, mem)
    if is_policy_question and not is_execution_request and not is_complex:
        return _route_knowledge_policy(normalized, mem)
    # 复杂/多目标 → 交给 LLM scenario_agent 拆解
    if is_complex and not is_execution_request:
        return _route_scenario_agent(normalized, state, mem)

    # ═══════════════════════════════════════════════════════════════════════════
    # 3. 简单状态查询 → simple_rule
    # ═══════════════════════════════════════════════════════════════════════════
    if action_type == "status_query" and not is_complex:
        return _route_simple_rule(normalized, mem)

    # ═══════════════════════════════════════════════════════════════════════════
    # 4a. 模糊座位引用 → clarification
    # ═══════════════════════════════════════════════════════════════════════════
    if normalized.get("ambiguous_seat_reference"):
        return _route_clarification("座位号不明确，请提供完整的座位号，如 11A、12C。")

    # ═══════════════════════════════════════════════════════════════════════════
    # 4a2. order context switch → 切换当前活跃订单（非换座）──
    # ═══════════════════════════════════════════════════════════════════════════
    if normalized.get("is_order_context_switch"):
        target_oid = normalized.get("switch_target_order_id") or normalized.get("normalized_order_id")
        return {
            "route": "order_context_switch",
            "workflow": "order_flight",
            "reason": f"用户要求切换到订单 {target_oid}",
            "required_modules": [],
            "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
            "should_call_agent": False,
            "force_intent_level": "query_only",
            "switch_target_order_id": target_oid,
            "memory_used_for_routing": False,
            "capability_required": None, "capability_supported": True,
            "confirmation_state": "none",
            "pending_action_valid": None, "pending_action_expired": None,
            "router_branch": "order_context_switch",
            "pending_action_exists": False,
        }

    # ═══════════════════════════════════════════════════════════════════════════
    # 4b. 显式敏感操作请求 → action_prepare（不执行，先创建 pending）──
    #     execution_forbidden 时强制降级为 query_only
    # ═══════════════════════════════════════════════════════════════════════════
    if is_execution_request and intent_hint == "execute":
        if execution_forbidden:
            # 用户明确表示只是咨询 → 降级为 query_only 路由
            if effective_order_id:
                return _route_scenario_agent(normalized, state, mem)
            return _route_clarification("好的，我不会执行取消或换座操作。请提供订单号以便查询。")
        target_seat = normalized.get("target_seat")
        if target_seat or effective_order_id:
            return _route_action_prepare(normalized, state, mem)

    # ═══════════════════════════════════════════════════════════════════════════
    # 5. 可能性/偏好请求 → policy_tool_answer
    #    V2.12: 隐式退票动作（这个票退了 / 这个订单退了）→ action_prepare
    # ═══════════════════════════════════════════════════════════════════════════
    if action_type in ("possibility_inquiry", "preference_request") and not is_execution_request:
        if effective_order_id:
            if _is_implicit_refund_action(normalized, state):
                return _route_action_prepare(normalized, state, mem)
            return _route_policy_tool_answer(normalized, state, mem)
        elif is_followup and (mem_order_id or session_topic or session_workflow):
            return _route_policy_tool_answer(normalized, state, mem)
        else:
            return _route_clarification("请提供订单号或相关订单信息。")

    # ═══════════════════════════════════════════════════════════════════════════
    # 6. followup 追问
    # ═══════════════════════════════════════════════════════════════════════════
    if is_followup and not effective_order_id:
        if session_order_id or mem_order_id or session_topic or session_workflow:
            if action_type == "fee_inquiry":
                return _route_knowledge_policy(normalized, mem)
            return _route_policy_tool_answer(normalized, state, mem)
    if is_followup and effective_order_id:
        if action_type in ("fee_inquiry", "policy_question"):
            return _route_knowledge_policy(normalized, mem)
        return _route_policy_tool_answer(normalized, state, mem)

    # ═══════════════════════════════════════════════════════════════════════════
    # 7. 复杂多目标 → scenario_agent
    # ═══════════════════════════════════════════════════════════════════════════
    if is_complex:
        return _route_scenario_agent(normalized, state, mem)

    # ═══════════════════════════════════════════════════════════════════════════
    # 8. fallback
    # ═══════════════════════════════════════════════════════════════════════════
    if effective_order_id:
        return _route_scenario_agent(normalized, state, mem)
    return _route_clarification("请问您想查询哪个订单？可以提供订单号，如 order_001。")


# ═══════════════════════════════════════════════════════════════════════════════
# 路由工厂函数
# ═══════════════════════════════════════════════════════════════════════════════

def _route_pending_action(pending, state):
    action = pending.get("action_name") or pending.get("action", "none")
    wf = "refund_cancel" if action == "cancel_order" else ("seat" if action == "change_seat" else "order_flight")
    return {
        "route": "pending_action", "workflow": wf,
        "reason": f"用户确认 pending action: {action} → {pending.get('target_seat', pending.get('order_id', ''))}",
        "required_modules": ["order_resolver", "executor"],
        "forbidden_sensitive_tools": [],
        "should_call_agent": False,
        "force_intent_level": "execute",
        "sensitive_action": action,
        "memory_used_for_routing": False,
        "capability_required": None, "capability_supported": True,
        "confirmation_state": "pending_action",
        "pending_action_valid": True, "pending_action_expired": False,
        "router_branch": "pure_confirmation_with_pending",
        "pending_action_exists": True,
    }


def _route_action_prepare(normalized, state, mem):
    """显式敏感操作请求 → action_prepare（创建 pending_action，不执行）。"""
    domain = normalized.get("detected_domain", "unknown")
    target_seat = normalized.get("target_seat")
    msg = normalized.get("raw_text", "")
    is_upgrade = normalized.get("is_upgrade_execution", False) or any(
        kw in msg for kw in ["升舱", "升级", "升到", "升成", "upgrade"])
    if is_upgrade:
        wf = "upgrade"
        action = "execute_upgrade"
    elif domain == "seat" or target_seat or any(kw in msg for kw in ["换到", "换座", "座位"]):
        wf = "seat"
        action = "change_seat"
    elif domain == "refund" or any(kw in msg for kw in ["取消", "退票", "退款"]):
        wf = "refund_cancel"
        action = "cancel_order"
    else:
        wf = "order_flight"
        action = "none"
    return {
        "route": "action_prepare", "workflow": wf,
        "reason": f"显式敏感操作请求 → 创建 pending_action（action={action}）",
        "required_modules": ["order_resolver", "policy_retriever"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "need_confirmation",
        "sensitive_action": action,
        "memory_used_for_routing": False,
        "capability_required": None, "capability_supported": True,
        "confirmation_state": "pending_action",
        "pending_action_valid": True, "pending_action_expired": False,
        "router_branch": "action_prepare",
        "pending_action_exists": False,
    }


def _route_unsupported(domain, normalized, mem):
    if domain == "booking":
        reason = "订票功能暂未实现。当前支持订单查询、退票咨询、座位查询与换座。"
    else:
        reason = "改签功能暂未实现。当前支持订单查询、退票咨询、座位查询与换座。"
    return {
        "route": "unsupported", "workflow": "unknown", "reason": reason,
        "required_modules": [],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": False,
        "fixed_answer": f"抱歉，{reason}",
        "memory_used_for_routing": False,
        "capability_required": normalized.get("capability_required"),
        "capability_supported": False,
        "confirmation_state": "none",
        "router_branch": "unsupported",
        "pending_action_exists": False,
    }


def _route_unsupported_with_context(capability, normalized, mem):
    reason = f"{capability} 功能暂未实现。"
    return {
        "route": "unsupported_with_context", "workflow": "seat", "reason": reason,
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
    return {
        "route": "knowledge_policy", "workflow": wf,
        "reason": f"费用/政策问句（action_type={normalized.get('action_type')}）",
        "required_modules": ["policy_retriever"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "query_only",
        "memory_used_for_routing": bool(mem.get("recent_topic")),
        "capability_required": normalized.get("capability_required"),
        "capability_supported": normalized.get("capability_supported", True),
        "router_branch": "knowledge_policy",
        "pending_action_exists": False,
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
        "router_branch": "simple_rule",
        "pending_action_exists": False,
    }


def _route_policy_tool_answer(normalized, state, mem):
    domain = normalized.get("detected_domain", "unknown")
    action = normalized.get("action_type", "")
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
        "reason": f"可能性/偏好请求（action_type={action}）",
        "required_modules": ["order_resolver", "policy_retriever", "tool_registry"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": "need_confirmation",
        "memory_used_for_routing": bool(mem.get("recent_order_id") or mem.get("recent_topic")),
        "capability_required": normalized.get("capability_required"),
        "capability_supported": normalized.get("capability_supported", True),
        "router_branch": "policy_tool_answer",
        "pending_action_exists": False,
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
        "reason": f"复杂/多目标请求（detected_domain={domain}）",
        "required_modules": ["scenario_planner", "order_resolver", "policy_retriever", "tool_registry"],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": True,
        "force_intent_level": None,
        "memory_used_for_routing": False,
        "capability_required": None, "capability_supported": True,
        "router_branch": "scenario_agent",
        "pending_action_exists": False,
    }


def _route_clarification(reason):
    return {
        "route": "clarification", "workflow": "unknown", "reason": reason,
        "required_modules": [],
        "forbidden_sensitive_tools": list(STATE_CHANGING_TOOLS),
        "should_call_agent": False,
        "fixed_answer": reason,
        "memory_used_for_routing": False,
        "capability_required": None, "capability_supported": True,
        "router_branch": "clarification",
        "pending_action_exists": False,
    }


def _is_any_rejection(msg: str) -> bool:
    stripped = msg.strip().rstrip("。！？.!?…~ 　")
    # 短词否定（精确匹配）
    if stripped in {"否", "不", "别", "没", "无", "不了", "不要", "不用", "不要了",
                    "no", "No", "NO", "n", "N", "non", "Non"}:
        return True
    # 以"不"开头的短消息（≤4字）在 pending 上下文中极可能是拒绝
    if stripped.startswith("不") and len(stripped) <= 4:
        return True
    return any(kw in msg for kw in [
        "不换", "别换", "不要换", "不想换", "不用换",
        "不取消", "别取消", "不要取消",
        "不退", "别退", "不要退", "不想退",
        "不退票", "不退款", "不退了",
        "算了", "先不", "不用了", "不需要",
    ])


def _has_seat_kw(msg):
    return any(kw in msg for kw in ["座", "seat", "靠窗", "过道", "中间", "出口排", "换座", "换到"])


def _has_refund_kw(msg):
    return any(kw in msg for kw in ["退款", "退票", "取消", "退", "不想要"])


def _is_implicit_refund_action(normalized: dict, state: dict) -> bool:
    """Detect implicit refund/cancel action via '这个票/这个订单 + 退了/取消'.

    Returns True if the message is a refund action request that references
    the session's last_order_id via implicit reference keywords.
    """
    msg = normalized.get("raw_text", "")
    # Must have cancel/refund action signal
    has_action = "退了" in msg or any(kw in msg for kw in ["取消这个订单", "取消这个票"])
    if not has_action:
        return False
    # Must have implicit order reference
    implicit_kw = ["这个票", "这张票", "这个订单", "这单", "我这个", "我那", "我这张"]
    if not any(kw in msg for kw in implicit_kw):
        return False
    # Must have session order context to resolve against
    if not state.get("last_order_id"):
        return False
    # Must not be fee-only
    if any(kw in msg for kw in ["多少钱", "扣多少", "费用"]):
        return False
    # Must not be execution-forbidden
    if normalized.get("execution_forbidden"):
        return False
    return True
