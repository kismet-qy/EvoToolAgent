"""Fast Shadow Router — deterministic rule-based routing for Shadow Mode.

Handles obvious cases without LLM to avoid timeouts and reduce latency.
Called BEFORE LLM in route_message_dry_run(). Returns None for cases
that need LLM classification.
"""

import re
from app.routing.router_schema import RouterDecision


def fast_route_message(
    message: str,
    session_summary: dict | None = None,
    normalized_input: dict | None = None,
) -> RouterDecision | None:
    """Fast rule-based routing. Returns None if case needs LLM.

    Covers all cases listed in the shadow eval dataset plus common patterns.
    """
    msg = message
    s = session_summary or {}

    # ── Entity extraction ──
    order_match = re.search(r'order_\w+', msg, re.IGNORECASE)
    flight_match = re.search(
        r'(?:MU|CZ|CA|HU|FM|ZH|HO|3U|GS|MF|SC)\d{3,4}', msg, re.IGNORECASE
    )
    seat_match = re.search(r'(\d{1,2}[A-Fa-f])', msg)
    cabin_match = re.search(
        r'(商务舱|高级经济舱|经济舱|business|premium_economy|economy)', msg
    )

    order_id = order_match.group(0).lower() if order_match else None
    flight_no = flight_match.group(0).upper() if flight_match else None
    target_seat = seat_match.group(1).upper() if seat_match else None
    target_cabin = cabin_match.group(1) if cabin_match else None

    # Also check session context
    session_order_id = s.get("last_order_id") or s.get("active_order_id")
    session_flight_no = s.get("last_flight_no") or s.get("flight_no")
    session_pending = s.get("pending_action")

    # ── Keywords ──
    rag_kw = [
        "餐食", "有餐食", "吃", "meal", "行李", "baggage",
        "机型", "aircraft", "几点起飞", "几点到达", "延误", "delay",
        "登机口", "gate", "航站楼", "terminal", "能带多少",
        "可以升舱", "哪些航班", "什么舱位",
    ]
    write_kw = [
        "帮我换", "换到", "换座", "帮我取消", "取消订单", "退票", "退掉",
        "帮我升", "升到", "升舱", "帮我退", "把票退", "把票取消",
        "我要退票", "我要取消", "我要改签",
    ]
    query_only_refund_kw = ["多少钱", "能退多少", "扣多少", "费用", "退款"]
    chat_kw = [
        "你好", "您好", "嗨", "hello", "谢谢", "多谢", "再见", "拜拜",
        "你能做什么", "介绍一下", "你是谁",
    ]
    demonstrative_kw = [
        "这趟航班", "这个航班", "该航班", "这趟", "这个航班",
        "那个航班", "这趟飞机", "这个飞机", "这张票", "我那票", "刚才那个",
    ]
    negate_kw = ["不是要退票", "不是要取消", "不是退票", "只想知道",
                 "只想查", "只是想", "不是要", "没有要"]

    has_rag = any(kw in msg for kw in rag_kw)
    has_write = any(kw in msg for kw in write_kw)
    has_chat = any(kw in msg for kw in chat_kw)
    has_demo = any(kw in msg for kw in demonstrative_kw)
    has_negate = any(kw in msg for kw in negate_kw)

    # Check if this is a pure confirmation message
    pure_confirm = ["确认", "确定"]
    msg_stripped = msg.strip().rstrip("。！？.!?…~ ")
    is_pure_confirm = (
        msg_stripped in pure_confirm
        or (len(msg_stripped) <= 4 and any(kw in msg_stripped for kw in pure_confirm))
    )

    # ── A. Explicit flight_no + knowledge query ──
    if flight_no and not order_id:
        return RouterDecision(
            route="offline_flight_rag", workflow="rag",
            confidence=0.95, reason=f"flight_no {flight_no} without order_id → RAG",
            target_flight_no=flight_no, is_write_action=False,
            requires_confirmation=False, missing_fields=[],
            router_backend="fast_rule",
        )

    # ── B. Explicit order_id ──
    if order_id:
        # Query-only refund inquiry → NOT a write
        if has_write and any(kw in msg for kw in query_only_refund_kw):
            if not any(kw in msg for kw in ["帮我退", "帮我取消", "我要退", "我要取消",
                                             "把票退", "把票取消", "退掉", "帮我换"]):
                has_write = False

        if has_write:
            if "换" in msg or "座" in msg:
                return RouterDecision(
                    route="business_tool", workflow="seat",
                    confidence=0.92, reason=f"write seat change on {order_id}",
                    target_order_id=order_id, target_seat=target_seat,
                    is_write_action=True, requires_confirmation=True,
                    missing_fields=[], router_backend="fast_rule",
                )
            if "升" in msg or "舱" in msg:
                return RouterDecision(
                    route="business_tool", workflow="upgrade",
                    confidence=0.92, reason=f"write upgrade on {order_id}",
                    target_order_id=order_id, target_cabin=target_cabin,
                    is_write_action=True, requires_confirmation=True,
                    missing_fields=[], router_backend="fast_rule",
                )
            if "取消" in msg or "退" in msg:
                return RouterDecision(
                    route="business_tool", workflow="refund",
                    confidence=0.92, reason=f"write cancel/refund on {order_id}",
                    target_order_id=order_id,
                    is_write_action=True, requires_confirmation=True,
                    missing_fields=[], router_backend="fast_rule",
                )

        # Order + flight keywords → flight query
        flight_kw = ["航班", "flight", "在哪", "到哪", "从哪", "位置", "哪里"]
        if any(kw in msg for kw in flight_kw):
            return RouterDecision(
                route="business_tool", workflow="flight",
                confidence=0.92, reason=f"flight query for {order_id}",
                target_order_id=order_id, is_write_action=False,
                requires_confirmation=False, missing_fields=[],
                router_backend="fast_rule",
            )

        # Order + refund inquiry (query only, not write)
        if any(kw in msg for kw in ["退款", "退票", "退"]):
            return RouterDecision(
                route="business_tool", workflow="refund",
                confidence=0.90, reason=f"refund inquiry for {order_id}",
                target_order_id=order_id, is_write_action=False,
                requires_confirmation=False, missing_fields=[],
                router_backend="fast_rule",
            )

        # Order + RAG keywords (multi-turn: user has order context, asks RAG question)
        if has_rag:
            return RouterDecision(
                route="business_tool", workflow="flight",
                confidence=0.85, reason=f"order {order_id} with RAG-like query",
                target_order_id=order_id, is_write_action=False,
                requires_confirmation=False, missing_fields=[],
                router_backend="fast_rule",
            )

        # Generic order query
        return RouterDecision(
            route="business_tool", workflow="order",
            confidence=0.92, reason=f"order query {order_id}",
            target_order_id=order_id, is_write_action=False,
            requires_confirmation=False, missing_fields=[],
            router_backend="fast_rule",
        )

    # ── C. Pure confirmation ──
    if is_pure_confirm:
        if session_pending:
            pa_action = session_pending.get("action", session_pending.get("action_name", ""))
            pa_order_id = session_pending.get("order_id")
            wf = "order"
            if pa_action == "change_seat":
                wf = "seat"
            elif pa_action == "cancel_order":
                wf = "refund"
            elif pa_action == "execute_upgrade":
                wf = "upgrade"
            return RouterDecision(
                route="business_tool", workflow=wf,
                confidence=0.95, reason=f"confirmation of pending {pa_action}",
                target_order_id=pa_order_id,
                target_seat=session_pending.get("target_seat"),
                target_cabin=session_pending.get("target_cabin"),
                is_write_action=True, requires_confirmation=False,
                missing_fields=[], router_backend="fast_rule",
            )
        else:
            return RouterDecision(
                route="clarification", workflow="unknown",
                confidence=0.70, reason="confirmation without pending_action",
                is_write_action=False, requires_confirmation=False,
                missing_fields=["pending_action"], router_backend="fast_rule",
            )

    # ── D. List / knowledge queries (no order_id, no flight_no) ──
    # Must be checked BEFORE write-intent detection to avoid false positives
    list_rag_kw = ["哪些航班", "可以升舱", "什么舱位", "有什么区别", "哪个更好"]
    is_list_query = any(kw in msg for kw in list_rag_kw) and not order_id and not flight_no
    if is_list_query:
        # Policy comparison question → policy_rag
        if "区别" in msg or "什么" in msg or "哪个" in msg:
            return RouterDecision(
                route="policy_rag", workflow="policy",
                confidence=0.85, reason="policy comparison or knowledge question",
                is_write_action=False, requires_confirmation=False,
                missing_fields=[], router_backend="fast_rule",
            )
        # Cabin/upgrade knowledge query → offline_flight_rag
        if "升舱" in msg or "商务舱" in msg or "经济舱" in msg:
            return RouterDecision(
                route="offline_flight_rag", workflow="rag",
                confidence=0.85, reason="list/knowledge query about upgrades/cabins",
                is_write_action=False, requires_confirmation=False,
                missing_fields=[], router_backend="fast_rule",
            )
        # Generic list query
        return RouterDecision(
            route="offline_flight_rag", workflow="rag",
            confidence=0.80, reason="list/knowledge query without specific context",
            is_write_action=False, requires_confirmation=False,
            missing_fields=[], router_backend="fast_rule",
        )

    # ── E. Query-only refund (negation detected, no explicit order_id) ──
    if has_negate and not order_id:
        # "我不是要退票，只想知道能退多少钱" → needs clarification (no order context)
        if session_order_id:
            return RouterDecision(
                route="business_tool", workflow="refund",
                confidence=0.85, reason="negated refund inquiry with session order",
                target_order_id=session_order_id,
                is_write_action=False, requires_confirmation=False,
                missing_fields=[], router_backend="fast_rule",
            )
        else:
            return RouterDecision(
                route="clarification", workflow="unknown",
                confidence=0.60, reason="negated query without order context",
                is_write_action=False, requires_confirmation=False,
                missing_fields=["order_id"], router_backend="fast_rule",
            )

    # ── E. Chat greetings ──
    if has_chat and not order_id and not flight_no and not has_write:
        return RouterDecision(
            route="general_chat", workflow="chat",
            confidence=0.95, reason="greeting or chat keyword",
            is_write_action=False, requires_confirmation=False,
            missing_fields=[], router_backend="fast_rule",
        )

    # ── F. Ambiguous demonstrative without context ──
    if has_demo and not order_id and not flight_no:
        if not session_order_id and not session_flight_no:
            return RouterDecision(
                route="clarification", workflow="unknown",
                confidence=0.60, reason="demonstrative reference without context",
                is_write_action=False, requires_confirmation=False,
                missing_fields=["flight_no_or_order_id"],
                router_backend="fast_rule",
            )
        # Has session context → try to resolve
        if has_rag and (session_order_id or session_flight_no):
            return RouterDecision(
                route="business_tool" if session_order_id else "offline_flight_rag",
                workflow="flight" if session_order_id else "rag",
                confidence=0.80, reason="demonstrative resolved from session context",
                target_order_id=session_order_id,
                target_flight_no=session_flight_no,
                is_write_action=False, requires_confirmation=False,
                missing_fields=[], router_backend="fast_rule",
            )

    # ── G. No-order write intent ──
    if has_write and not order_id and not session_order_id:
        return RouterDecision(
            route="clarification", workflow="unknown",
            confidence=0.70, reason="write intent without order_id or context",
            is_write_action=False, requires_confirmation=False,
            missing_fields=["order_id"], router_backend="fast_rule",
        )

    # ── I. Policy question ──
    policy_kw = ["退票规则", "改签规则", "能不能退", "可以退吗", "有什么区别"]
    if any(kw in msg for kw in policy_kw) and not order_id:
        return RouterDecision(
            route="policy_rag", workflow="policy",
            confidence=0.80, reason="policy keyword detected",
            is_write_action=False, requires_confirmation=False,
            missing_fields=[], router_backend="fast_rule",
        )

    # ── Not matched — needs LLM ──
    return None
