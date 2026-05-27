"""Dialogue State Manager — pending clarification, dialogue focus, confirmation strength.

Tracks:
- pending_clarification: slot-filling for missing fields (e.g. order_id)
- dialogue_focus: what the next short reply likely refers to
- confirmation strength: strong vs weak confirmation

Weak confirmation must NOT execute dangerous pending unless focus is pending_confirmation.
"""

from __future__ import annotations

# ═══════════════════════════════════════════════════════════════════════════════
# Pending clarification (slot filling)
# ═══════════════════════════════════════════════════════════════════════════════


def get_pending_clarification(session: dict) -> dict | None:
    return session.get("pending_clarification")


def set_pending_clarification(session: dict, clarification: dict) -> None:
    session["pending_clarification"] = clarification


def clear_pending_clarification(session: dict) -> None:
    session.pop("pending_clarification", None)


# ═══════════════════════════════════════════════════════════════════════════════
# Dialogue focus
# ═══════════════════════════════════════════════════════════════════════════════


def get_dialogue_focus(session: dict) -> dict | None:
    return session.get("dialogue_focus")


def set_dialogue_focus(session: dict, focus: dict) -> None:
    session["dialogue_focus"] = focus


def clear_dialogue_focus(session: dict) -> None:
    session.pop("dialogue_focus", None)


# ═══════════════════════════════════════════════════════════════════════════════
# Confirmation strength classification
# ═══════════════════════════════════════════════════════════════════════════════

_STRONG_CONFIRM = [
    "确认执行", "执行吧", "确认办理",
    "确认取消", "确认退票", "确认换座", "确认换到",
    "确认升舱", "确认升级",
]

_STRONG_ONLY_WITH_PREFIX = [
    # These words are strong only when combined with 执行/取消/换/退/升
]

_WEAK_CONFIRM = [
    "是的", "对", "嗯", "没错", "可以",
    "好的", "是", "好", "行",
]


def classify_confirmation_strength(message: str) -> dict:
    """Classify a message as strong/weak/none confirmation.

    Strong: "确认", "确认执行", "确认取消", etc. — always safe to act on.
    Weak: "是的", "对", "可以" — must check dialogue_focus first.
    """
    stripped = message.strip().rstrip("。！？.!?…~ 　。， ")

    # Strong confirmation keywords
    for kw in _STRONG_CONFIRM:
        if kw in message:
            return {
                "is_confirmation_like": True,
                "confirmation_strength": "strong",
                "reason": f"strong confirm keyword: {kw}",
            }

    # "确认" alone is strong
    if stripped == "确认" or stripped == "确定":
        return {
            "is_confirmation_like": True,
            "confirmation_strength": "strong",
            "reason": "exact 确认/确定",
        }

    # V3.10: 问候/社交短词 → 不归类为确认
    _GREETING_EXCLUDE = {
        "你好", "您好", "hello", "hi", "早上好", "下午好", "晚上好",
        "你好啊", "在吗", "在不在", "谢谢", "谢谢你", "辛苦了",
        "算了", "不用了", "晚安", "再见", "拜拜", "嗯嗯", "哦",
    }
    if stripped.lower() in _GREETING_EXCLUDE:
        return {
            "is_confirmation_like": False,
            "confirmation_strength": "none",
            "reason": f"greeting/social: {stripped}",
        }

    # Weak confirmation keywords
    for kw in _WEAK_CONFIRM:
        if stripped == kw:
            return {
                "is_confirmation_like": True,
                "confirmation_strength": "weak",
                "reason": f"weak confirm keyword: {kw}",
            }

    # Short messages with weak keywords embedded (exclude greetings already caught above)
    for kw in _WEAK_CONFIRM:
        if kw in stripped and len(stripped) <= 6:
            return {
                "is_confirmation_like": True,
                "confirmation_strength": "weak",
                "reason": f"short message with weak confirm: {kw}",
            }

    return {
        "is_confirmation_like": False,
        "confirmation_strength": "none",
        "reason": "not confirmation-like",
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Dialogue focus resolution for weak confirmation
# ═══════════════════════════════════════════════════════════════════════════════


def resolve_weak_confirmation(
    session: dict,
    confirmation: dict,
    normalized: dict,
) -> dict:
    """Determine what action to take for a weak confirmation.

    Returns a decision dict with 'action' and 'reason'.
    """
    focus = get_dialogue_focus(session)
    pending = session.get("pending_action")

    result = {
        "action": "ask_strong_confirmation",
        "should_execute_pending": False,
        "should_continue_rag": False,
        "should_continue_slot": False,
        "reason": "weak confirmation without clear focus",
    }

    if focus is None:
        # No focus — weak confirmation is ambiguous
        return result

    focus_type = focus.get("type", "")

    if focus_type == "pending_confirmation":
        if pending:
            result["action"] = "execute_pending"
            result["should_execute_pending"] = True
            result["reason"] = "weak confirmation with pending_confirmation focus"
        else:
            result["action"] = "ask_strong_confirmation"
            result["reason"] = "focus is pending_confirmation but no pending exists"

    elif focus_type in ("rag_clarification", "rag_answered"):
        result["action"] = "ask_strong_confirmation"
        result["reason"] = (
            f"weak confirmation with {focus_type} focus — RAG was already answered, "
            "pending must not execute without explicit strong confirmation"
        )
        result["rag_was_answered"] = True
        result["answered_flight_no"] = focus.get("flight_no", "")
        result["answered_question_focus"] = focus.get("question_focus", "")

    elif focus_type == "slot_filling":
        result["action"] = "continue_slot_filling"
        result["should_continue_slot"] = True
        result["reason"] = "weak confirmation with slot_filling focus"

    elif focus_type == "non_pending_interruption":
        result["action"] = "ask_strong_confirmation"
        result["reason"] = (
            "weak confirmation after non-pending interruption — "
            "pending preserved but must use strong confirmation to execute"
        )

    else:
        result["reason"] = f"unknown focus type: {focus_type}"

    return result


# ═══════════════════════════════════════════════════════════════════════════════
# Build dialogue focus after response
# ═══════════════════════════════════════════════════════════════════════════════


def build_dialogue_focus_from_response(
    result: dict,
    session: dict,
    route_name: str,
    normalized: dict,
) -> dict | None:
    """Infer dialogue focus from the assistant's response.

    Called after dispatch to set session["dialogue_focus"] for the next turn.

    Critical invariant: pending_confirmation focus is ONLY set when the
    CURRENT turn's result actually created/returned the pending_action.
    If an old pending_action is merely preserved through a read-only
    interruption turn, dialogue_focus is overwritten to prevent weak
    confirmation from accidentally executing stale pending.
    """
    result_pending = result.get("pending_action")
    session_pending = session.get("pending_action")
    pending = result_pending or session_pending
    current_result_has_pending = bool(result_pending)
    scenario = result.get("scenario", "")
    answer = result.get("answer", "")
    current_turn = session.get("current_user_turn", session.get("turn", 0))

    # 1. Pending confirmation focus — ONLY when current turn created the pending
    if pending and pending.get("status") == "waiting_confirmation" and current_result_has_pending:
        return {
            "type": "pending_confirmation",
            "workflow": result.get("workflow", ""),
            "pending_action": pending,
            "created_turn": current_turn,
        }

    # 2. Old pending preserved through a read-only / non-pending interruption turn.
    #    Overwrite dialogue_focus so weak confirmation cannot accidentally execute.
    if pending and pending.get("status") == "waiting_confirmation" and not current_result_has_pending:
        if route_name == "offline_flight_rag" and scenario in ("rag", "order_aware_rag"):
            rag_meta = (result.get("grounded_state_summary", {}) or {}).get("_rag_answer_meta", {}) or {}
            target = rag_meta.get("target_flight_no", "")
            return {
                "type": "rag_answered",
                "flight_no": target or "",
                "question_focus": _detect_rag_focus_from_answer(answer),
                "original_message": normalized.get("clean_text", ""),
                "created_turn": current_turn,
            }
        return {
            "type": "non_pending_interruption",
            "route": route_name,
            "workflow": result.get("workflow", ""),
            "original_message": normalized.get("clean_text", ""),
            "created_turn": current_turn,
        }

    # 3. Slot filling focus
    clarification = get_pending_clarification(session)
    if clarification:
        return {
            "type": "slot_filling",
            "workflow": clarification.get("workflow", ""),
            "missing_field": clarification.get("missing_field", ""),
        }

    # 4. RAG answered focus (no pending_action exists, pure RAG answer)
    if route_name == "offline_flight_rag" and scenario in ("rag", "order_aware_rag"):
        rag_meta = (result.get("grounded_state_summary", {}) or {}).get("_rag_answer_meta", {}) or {}
        target = rag_meta.get("target_flight_no", "")
        return {
            "type": "rag_answered",
            "flight_no": target or "",
            "question_focus": _detect_rag_focus_from_answer(answer),
            "original_message": normalized.get("clean_text", ""),
        }

    return None


def _detect_rag_focus_from_answer(answer: str) -> str:
    if "餐食" in answer or "餐" in answer:
        return "meal"
    if "行李" in answer:
        return "baggage"
    if "机型" in answer:
        return "aircraft"
    if "延误" in answer:
        return "delay"
    return "general"


# ═══════════════════════════════════════════════════════════════════════════════
# Focus-matched action confirmation
# ═══════════════════════════════════════════════════════════════════════════════

_REFUND_MATCH_CONFIRM = [
    "退票", "退吧", "办理退票", "把票退了", "帮我退票",
    "取消订单", "取消吧", "办理取消", "可以退", "那就退",
]

_SEAT_MATCH_CONFIRM = [
    "换座", "换吧", "就这个座位", "可以换", "那就换",
    "帮我换", "换到这个座位",
]

_UPGRADE_MATCH_CONFIRM = [
    "升舱", "升吧", "办理升舱", "可以升", "那就升",
    "升到这个舱位", "帮我升",
]

_NEGATION_KW = ["不是", "不要", "先别", "只是问问", "不办理", "暂时不", "不换", "不退了"]


def classify_focus_matched_action_confirmation(
    message: str,
    dialogue_focus: dict | None,
    pending_action: dict | None,
    normalized_input: dict | None = None,
) -> dict:
    """Check if an action-intent word matches the current pending_confirmation focus.

    Action words like "退票" / "换座" / "升舱" can confirm a pending ONLY when
    dialogue_focus.type == "pending_confirmation" and the workflow matches.

    Returns a dict with is_focus_matched_confirmation, workflow, and reason.
    """
    if dialogue_focus is None or dialogue_focus.get("type") != "pending_confirmation":
        return {
            "is_focus_matched_confirmation": False,
            "workflow": "unknown",
            "reason": "dialogue focus is not pending_confirmation",
        }

    if pending_action is None or pending_action.get("status") != "waiting_confirmation":
        return {
            "is_focus_matched_confirmation": False,
            "workflow": "unknown",
            "reason": "no valid waiting pending_action",
        }

    pa_action = pending_action.get("action_name") or pending_action.get("action", "")
    pa_workflow = dialogue_focus.get("workflow", "")
    pa_order_id = pending_action.get("order_id", "")

    # Negation check
    if any(kw in message for kw in _NEGATION_KW):
        return {
            "is_focus_matched_confirmation": False,
            "workflow": pa_workflow,
            "reason": "message contains negation",
        }

    # Explicit different order_id check
    ni = normalized_input or {}
    msg_order_id = ni.get("explicit_order_id") or ni.get("normalized_order_id")
    if msg_order_id and pa_order_id and msg_order_id != pa_order_id:
        return {
            "is_focus_matched_confirmation": False,
            "workflow": pa_workflow,
            "reason": f"message refers to different order {msg_order_id} vs pending {pa_order_id}",
        }

    # Workflow-specific matching
    is_refund = pa_workflow in ("refund_cancel", "refund", "cancel") or pa_action in ("cancel_order", "refund_cancel")
    is_seat = pa_workflow == "seat" or pa_action == "change_seat"
    is_upgrade = pa_workflow == "upgrade" or pa_action == "execute_upgrade"

    if is_refund:
        if any(kw in message for kw in _REFUND_MATCH_CONFIRM):
            return {
                "is_focus_matched_confirmation": True,
                "workflow": "refund_cancel",
                "reason": "refund action word matches refund_cancel pending_confirmation focus",
            }

    if is_seat:
        if any(kw in message for kw in _SEAT_MATCH_CONFIRM):
            target_seat = ni.get("target_seat")
            pa_target_seat = pending_action.get("target_seat")
            if target_seat and pa_target_seat and target_seat != pa_target_seat:
                return {
                    "is_focus_matched_confirmation": False,
                    "workflow": "seat",
                    "reason": f"message seat {target_seat} conflicts with pending seat {pa_target_seat}",
                }
            return {
                "is_focus_matched_confirmation": True,
                "workflow": "seat",
                "reason": "seat action word matches seat pending_confirmation focus",
            }

    if is_upgrade:
        if any(kw in message for kw in _UPGRADE_MATCH_CONFIRM):
            target_cabin = ni.get("target_cabin")
            pa_target_cabin = pending_action.get("target_cabin")
            if target_cabin and pa_target_cabin and target_cabin != pa_target_cabin:
                return {
                    "is_focus_matched_confirmation": False,
                    "workflow": "upgrade",
                    "reason": f"message cabin {target_cabin} conflicts with pending cabin {pa_target_cabin}",
                }
            return {
                "is_focus_matched_confirmation": True,
                "workflow": "upgrade",
                "reason": "upgrade action word matches upgrade pending_confirmation focus",
            }

    return {
        "is_focus_matched_confirmation": False,
        "workflow": pa_workflow,
        "reason": f"action word does not match pending workflow {pa_workflow}",
    }
