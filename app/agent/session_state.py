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
    old = session.get("pending_action")
    session["pending_action"] = None
    session["confirmation_state"] = "none"
    return old


# ═══════════════════════════════════════════════════════════════════════════════
# Canonical pending_action schema — V3.3 centralized
# ═══════════════════════════════════════════════════════════════════════════════

_WF_FROM_ACTION = {
    "change_seat": "seat",
    "cancel_order": "refund_cancel",
    "refund_cancel": "refund_cancel",
    "execute_upgrade": "upgrade",
}


def normalize_pending_action(pending: dict, current_turn: int | None = None) -> dict:
    """Normalize any pending_action dict to the canonical schema.

    Always ensures: created_user_turn, expires_after_user_turns,
    action, action_name, workflow, status.
    Converts legacy created_turn/expires_after_turns fields.
    """
    p = dict(pending)  # shallow copy to avoid mutating caller's dict

    # ── created_user_turn ──
    if "created_user_turn" not in p or not p.get("created_user_turn"):
        legacy = p.get("created_turn", 0)
        p["created_user_turn"] = legacy if legacy else (current_turn or 0)

    # ── expires_after_user_turns ──
    if "expires_after_user_turns" not in p or not p.get("expires_after_user_turns"):
        legacy = p.get("expires_after_turns", 0)
        p["expires_after_user_turns"] = legacy if legacy else 3

    # ── action / action_name ──
    if not p.get("action_name"):
        p["action_name"] = p.get("action", "")
    if not p.get("action"):
        p["action"] = p.get("action_name", "")

    # ── workflow ──
    if not p.get("workflow"):
        action = p.get("action_name") or p.get("action", "")
        p["workflow"] = _WF_FROM_ACTION.get(action, "order_flight")

    # ── status ──
    if not p.get("status"):
        p["status"] = "waiting_confirmation"

    return p


def create_pending_action(
    action: str,
    workflow: str = "",
    order_id: str = "",
    current_turn: int = 0,
    source: str = "",
    expires_after_user_turns: int = 3,
    **kwargs,
) -> dict:
    """Create a canonical pending_action dict.

    All pending creation MUST use this function.
    Extra fields (target_seat, current_seat, refund_amount, etc.) go via **kwargs.
    """
    wf = workflow or _WF_FROM_ACTION.get(action, "order_flight")
    pending = {
        "action": action,
        "action_name": action,
        "workflow": wf,
        "order_id": order_id,
        "status": "waiting_confirmation",
        "created_user_turn": current_turn,
        "expires_after_user_turns": expires_after_user_turns,
        "source": source,
    }
    pending.update(kwargs)
    return pending


def is_pending_expired(pending: dict, current_turn: int) -> bool:
    """Single canonical expiration check.

    Normalizes the pending first, so any schema variant is handled correctly.
    Returns True if pending has expired.
    """
    p = normalize_pending_action(pending)
    created = p["created_user_turn"]
    expires = p["expires_after_user_turns"]
    return created > 0 and (current_turn - created) > expires


def has_valid_pending_action(session: dict, current_turn: int) -> bool:
    pending = get_pending_action(session)
    if not pending:
        return False
    return not is_pending_expired(pending, current_turn)


def set_pending_action_with_focus(session: dict, pending: dict) -> None:
    """Atomically set pending_action AND dialogue_focus to pending_confirmation.

    Must be called by every dangerous-pending creation path (seat change,
    refund/cancel, upgrade) so that the next turn's weak confirmation can
    find dialogue_focus.type == "pending_confirmation".
    """
    p = normalize_pending_action(pending)
    set_pending_action(session, p)
    from app.agent.dialogue_state import set_dialogue_focus
    set_dialogue_focus(session, {
        "type": "pending_confirmation",
        "workflow": p.get("workflow", ""),
        "action": p.get("action", ""),
        "order_id": p.get("order_id", ""),
        "target_seat": p.get("target_seat"),
        "target_cabin": p.get("target_cabin"),
        "created_turn": session.get("current_user_turn", session.get("turn", 0)),
    })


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
