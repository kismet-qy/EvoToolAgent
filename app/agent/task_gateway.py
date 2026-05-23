"""Task Gateway — 确定性 gate，在 intent_router fallback 之前决定本轮类型。

原则:
- 先检测强结构化信号（确认/拒绝/座位号/订单号/推荐引用/上下文切换）
- 无业务信号且非 pending 相关 → general_chat
- 有业务信号 → 继续走 route_intent + _dispatch
"""

from app.agent.runtime_turn import (
    TurnIntent, RuntimeDecision, RouteType, intent_from_normalized,
)


def decide_turn(
    normalized: dict, session: dict, merged_context: dict | None = None,
) -> RuntimeDecision:
    """核心 gate：一次调用，返回 RuntimeDecision。"""
    ti = intent_from_normalized(normalized)
    pending = session.get("pending_action")

    # ── 1. 直接座位选择（有座位号且消息以座位号为主）—— 优先于 pending_confirmation ──
    if ti.has_target_seat and ti.target_seat:
        # Only treat as pure seat selection if the message is short (just the seat number)
        # Otherwise it's a full business request like "帮我把 order_001 换到 14A"
        raw = ti.raw_text.strip()
        # Check: message is primarily just a seat number (≤8 chars), not a verbose request
        is_pure_seat_msg = (
            len(raw) <= 8 or
            raw.upper() == ti.target_seat.upper() or
            raw.upper() in (ti.target_seat.upper(), ti.target_seat.upper() + "。")
        )
        if is_pure_seat_msg and not ti.has_explicit_order_id:
            return RuntimeDecision(
                route=RouteType.SEAT_SELECTION,
                reason=f"explicit_seat_{ti.target_seat}",
                target_seat=ti.target_seat,
                order_id=ti.normalized_order_id,
                is_write_intent=True, is_read_only=False,
                should_create_pending=True,
                workflow="seat",
            )

    # ── 2. 订单上下文切换请求 —— 优先于 pending_confirmation ──
    if ti.is_order_context_request:
        return RuntimeDecision(
            route=RouteType.ORDER_CONTEXT_REQUEST,
            reason="order_context_request",
            order_id=ti.normalized_order_id,
            is_write_intent=False, is_read_only=True,
        )

    # ── 4. 纯确认/拒绝 + pending ──
    # 条件：is_pure_confirmation + 无业务信号 + 非寒暄
    _greeting_kw = ["你好", "您好", "嗨", "hello", "hi", "谢谢", "再见", "拜拜",
                    "早上好", "晚上好", "晚安", "在吗"]
    is_greeting = any(k in ti.raw_text for k in _greeting_kw)
    if pending and ti.is_pure_confirmation and not ti.has_business_signal and not is_greeting:
        return RuntimeDecision(
            route=RouteType.PENDING_CONFIRMATION,
            reason="pure_confirmation_with_pending",
            is_write_intent=True, is_read_only=False,
            should_execute_pending=True, should_clear_pending=False,
            workflow=_pending_workflow(pending),
        )

    if pending and ti.is_rejection:
        return RuntimeDecision(
            route=RouteType.PENDING_REJECTION,
            reason="rejection_with_pending",
            is_write_intent=False, is_read_only=True,
            should_clear_pending=True, should_execute_pending=False,
        )

    # ── 5. 有业务信号 → 继续走旧路由 ──
    if ti.has_business_signal:
        if ti.is_execution_forbidden:
            return RuntimeDecision(
                route=RouteType.BUSINESS_QUERY,
                reason="business_with_execution_forbidden",
                order_id=ti.normalized_order_id or _session_order_id(session),
                is_write_intent=False, is_read_only=True,
                execution_forbidden=True,
                should_call_llm=True, should_call_tool=True,
                fallback_route="scenario_agent",
                force_intent_level="query_only",
            )
        return RuntimeDecision(
            route=RouteType.BUSINESS_QUERY,
            reason="business_signal_detected",
            order_id=ti.normalized_order_id or _session_order_id(session),
            is_write_intent=ti.intent_level == "execute",
            is_read_only=ti.intent_level != "execute",
            should_call_llm=True, should_call_tool=True,
            execution_forbidden=ti.is_execution_forbidden,
            fallback_route="scenario_agent",
        )

    # ── 6. 有 pending 但消息非确认/拒绝 → 可能是新的业务话题 ──
    if pending:
        return RuntimeDecision(
            route=RouteType.GENERAL_CHAT,
            reason="no_business_signal_with_pending_not_confirmation",
            is_write_intent=False, is_read_only=True,
            should_call_llm=True,
        )

    # ── 7. 无业务信号、无 pending → general_chat ──
    return RuntimeDecision(
        route=RouteType.GENERAL_CHAT,
        reason="no_business_signal",
        is_write_intent=False, is_read_only=True,
        should_call_llm=True,
    )


# ── helpers ──────────────────────────────────────────────────────────────────

def _pending_workflow(pending: dict) -> str:
    action = pending.get("action", pending.get("action_name", ""))
    if action == "cancel_order":
        return "refund_cancel"
    if action == "change_seat":
        return "seat"
    if action == "execute_upgrade":
        return "upgrade"
    return "order_flight"


def _session_order_id(session: dict) -> str | None:
    return session.get("last_order_id")
