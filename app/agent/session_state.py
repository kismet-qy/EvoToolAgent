"""Session State Contract — centralized session state management.

Normalizes session field access so no workflow mutates raw session fields independently.
"""

from __future__ import annotations

# ═══════════════════════════════════════════════════════════════════════════════
# Field access helpers
# ═══════════════════════════════════════════════════════════════════════════════


def get_pending_action(session: dict) -> dict | None:
    return session.get("pending_action")


def has_pending_action(session: dict) -> bool:
    return bool(session.get("pending_action"))


def set_pending_action(session: dict, pending: dict) -> None:
    session["pending_action"] = pending
    session["confirmation_state"] = "pending_action"


def clear_pending_action(session: dict) -> dict | None:
    old = session.pop("pending_action", None)
    session["confirmation_state"] = "none"
    return old


def has_valid_pending_action(session: dict, current_turn: int) -> bool:
    pending = get_pending_action(session)
    if not pending:
        return False
    created = pending.get("created_user_turn") or pending.get("created_turn", 0)
    expires = pending.get("expires_after_user_turns") or pending.get("expires_after_turns", 3)
    return created > 0 and (current_turn - created) <= expires


# ═══════════════════════════════════════════════════════════════════════════════
# Expired pending action — explicit session-level state for recently-expired pendings
# ═══════════════════════════════════════════════════════════════════════════════


def get_expired_pending_action(session: dict) -> dict | None:
    return session.get("expired_pending_action")


def set_expired_pending_action(session: dict, pending: dict, current_turn: int | None = None) -> None:
    expired = dict(pending)
    expired["status"] = "expired"
    expired["expired_at_turn"] = current_turn if current_turn is not None else session.get("turn", 0)
    session["expired_pending_action"] = expired


def clear_expired_pending_action(session: dict) -> None:
    session.pop("expired_pending_action", None)


def update_last_order_context(session: dict, order_id: str, source: str = "") -> None:
    session["last_order_id"] = order_id
    if source:
        session["last_resolved_order_source"] = source


def update_last_flight_context(session: dict, flight_id: str, flight_no: str, source: str = "") -> None:
    session["last_flight_id"] = flight_id
    session["last_flight_no"] = flight_no
    if source:
        session["last_flight_resolution_source"] = source


def summarize_session_state(session: dict) -> dict:
    return {
        "session_id": session.get("session_id", ""),
        "user_id": session.get("user_id", ""),
        "turn": session.get("turn", 0),
        "current_user_turn": session.get("current_user_turn", 0),
        "last_order_id": session.get("last_order_id"),
        "last_flight_id": session.get("last_flight_id"),
        "last_flight_no": session.get("last_flight_no"),
        "last_workflow": session.get("last_workflow"),
        "last_topic": session.get("last_topic"),
        "pending_action": session.get("pending_action"),
        "pending_action_exists": bool(session.get("pending_action")),
        "confirmation_state": session.get("confirmation_state", "none"),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Resolved conversation context
# ═══════════════════════════════════════════════════════════════════════════════


def resolve_conversation_context(
    message: str,
    normalized_input: dict | None,
    session: dict,
) -> dict:
    """Central context resolver — single source of truth for order/flight/pending resolution.

    Returns a dict that every dispatch path should use instead of re-resolving independently.
    """
    ni = normalized_input or {}

    explicit_order_id = ni.get("explicit_order_id") or ni.get("normalized_order_id")
    session_order_id = session.get("last_order_id")
    pending = get_pending_action(session)
    pending_order_id = pending.get("order_id") if pending else None
    session_flight_id = session.get("last_flight_id")
    session_flight_no = session.get("last_flight_no")

    # ── Order resolution ──
    resolved_order_id = None
    order_resolution_source = None

    if explicit_order_id:
        resolved_order_id = explicit_order_id
        order_resolution_source = "explicit"
    elif _has_implicit_this_ref(message) and session_order_id:
        resolved_order_id = session_order_id
        order_resolution_source = "session_last_order"
    elif _has_implicit_workflow_ref(message, session):
        resolved_order_id = session_order_id
        order_resolution_source = "session_last_order"
    elif pending_order_id:
        resolved_order_id = pending_order_id
        order_resolution_source = "pending_action"

    # ── Flight resolution ──
    resolved_flight_id = session_flight_id
    resolved_flight_no = session_flight_no
    flight_resolution_source = "session_last_flight" if session_flight_id else None

    # ── Confirmation / followup ──
    is_confirmation = ni.get("is_pure_confirmation", False) or ni.get("is_confirmation", False)
    is_followup = ni.get("is_followup", False)
    implicit_reference_type = _detect_implicit_ref_type(message, session)

    return {
        "resolved_order_id": resolved_order_id,
        "order_resolution_source": order_resolution_source,
        "resolved_flight_id": resolved_flight_id,
        "resolved_flight_no": resolved_flight_no,
        "flight_resolution_source": flight_resolution_source,
        "pending_action": pending,
        "pending_action_exists": bool(pending),
        "pending_action_valid": has_valid_pending_action(
            session, session.get("current_user_turn", session.get("turn", 0)),
        ) if pending else False,
        "is_confirmation": is_confirmation,
        "is_followup": is_followup,
        "implicit_reference_type": implicit_reference_type,
    }


def _has_implicit_this_ref(message: str) -> bool:
    """Message refers to 'this ticket/order/flight'."""
    refs = [
        "这个票", "这张票", "这票", "这个订单", "这订单",
        "这个航班", "这航班", "我的票", "我的订单", "我的航班",
        "那张票", "那个订单", "帮我把这个票退了", "帮我把这个订单退了",
    ]
    return any(r in message for r in refs)


def _has_implicit_workflow_ref(message: str, session: dict) -> bool:
    """Message refers to a workflow action without explicit order_id (e.g. '退票', '换座')."""
    wf = session.get("last_workflow") or session.get("last_topic")
    if not wf:
        return False
    # "退票" / "取消" without order_id, and session has an active order
    has_action = any(kw in message for kw in ["退票", "取消", "换座", "升舱", "退款"])
    has_explicit_order = any(kw in message for kw in ["order_", "订单号"])
    return has_action and not has_explicit_order and bool(session.get("last_order_id"))


def _detect_implicit_ref_type(message: str, session: dict) -> str | None:
    if _has_implicit_this_ref(message):
        return "this_order"
    if _has_implicit_workflow_ref(message, session):
        return "workflow_action"
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# Fake confirmation prevention
# ═══════════════════════════════════════════════════════════════════════════════

_CONFIRMATION_PATTERNS = [
    "确认办理", "是否确认", "请确认", "确认后",
    "是否执行", "确认取消", "确认退票", "确认换",
    "确认升舱", "确认后我", "要确认吗",
]


def answer_asks_for_confirmation(answer: str) -> bool:
    """Check if the answer text contains confirmation-asking language."""
    return any(p in answer for p in _CONFIRMATION_PATTERNS)


def guarantee_pending_action_for_confirmation_answer(
    result: dict,
    session: dict,
    pending: dict | None,
    workflow: str,
) -> tuple[dict, dict | None]:
    """Post-dispatch invariant: if answer asks for confirmation for a dangerous workflow,
    ensure pending_action exists.

    Returns (possibly_rewritten_result, possibly_corrected_pending).
    """
    answer = result.get("answer", "")
    if not answer_asks_for_confirmation(answer):
        return result, pending

    dangerous_workflows = {"seat", "refund_cancel", "upgrade"}
    if workflow not in dangerous_workflows:
        return result, pending

    # Answer asks for confirmation for a dangerous workflow — pending must exist
    if pending is not None:
        return result, pending

    # Fake confirmation detected — rewrite answer to query-only
    safe_answer = (
        f"{answer}\n\n"
        f"[注意：系统无法创建待确认操作。请重新发起请求。]"
    )
    result["answer"] = safe_answer
    result["intent_level"] = "query_only"
    result["pending_action"] = None
    result["write_action_executed"] = False
    return result, None
