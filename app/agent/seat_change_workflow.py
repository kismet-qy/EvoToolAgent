"""Seat Change Workflow — V2.0.4 确定性换座状态机。

States: prepare → waiting_confirmation → executing → verified_success | verification_failed
"""

from app.tools.base import TOOL_REGISTRY
from app.agent.executor import execute_tool as executor_execute_tool, STATE_CHANGING_TOOLS


# ═══════════════════════════════════════════════════════════════════════════════
# 1. prepare_seat_change
# ═══════════════════════════════════════════════════════════════════════════════

async def prepare_seat_change(
    session_scratchpad: dict,
    order_id: str,
    target_seat: str,
    current_user_turn: int,
    db_session,
) -> dict:
    """准备换座：验证可用性 → 创建 pending_action。不执行写操作。"""
    result = {
        "stage": "prepare",
        "write_action_executed": False,
        "pending_action_created": False,
        "target_seat": target_seat,
        "order_id": order_id,
        "current_seat": None,
        "available": False,
        "blocked_reason": "",
    }

    tool = TOOL_REGISTRY.get("get_order_info")
    if not tool:
        result["blocked_reason"] = "get_order_info tool not found"
        return result

    r = await tool.execute(db_session, order_id=order_id)
    if r.status != "ok" or not r.data:
        result["blocked_reason"] = f"order {order_id} not found"
        return result

    result["current_seat"] = r.data.get("current_seat") if isinstance(r.data, dict) else None

    # Fetch seat map
    tool = TOOL_REGISTRY.get("get_seat_map")
    if not tool:
        result["blocked_reason"] = "get_seat_map tool not found"
        return result

    r = await tool.execute(db_session, order_id=order_id)
    if r.status != "ok" or not r.data:
        result["blocked_reason"] = "seat map unavailable"
        return result

    seats = r.data.get("seats", []) if isinstance(r.data, dict) else []
    target_info = None
    for s in seats:
        if s.get("seat_no") == target_seat:
            target_info = s
            break

    if not target_info:
        result["blocked_reason"] = f"seat {target_seat} does not exist on this flight"
        return result

    target_status = target_info.get("status", "")
    if target_status in ("occupied", "blocked"):
        result["blocked_reason"] = f"seat {target_seat} is {target_status} and cannot be selected"
        return result

    # Target seat available → create pending_action
    result["available"] = True
    from app.agent.session_state import create_pending_action
    pending = create_pending_action(
        action="change_seat",
        workflow="seat",
        order_id=order_id,
        current_turn=current_user_turn,
        source="explicit_seat_change_request",
        expires_after_user_turns=3,
        target_seat=target_seat,
        current_seat=result["current_seat"],
    )
    from app.agent.session_state import set_pending_action_with_focus
    set_pending_action_with_focus(session_scratchpad, pending)
    session_scratchpad["seat_workflow_stage"] = "waiting_confirmation"
    result["pending_action_created"] = True
    result["pending_action"] = pending

    return result


# ═══════════════════════════════════════════════════════════════════════════════
# 2. execute_pending_seat_change
# ═══════════════════════════════════════════════════════════════════════════════

async def execute_pending_seat_change(
    session_scratchpad: dict,
    user_message: str,
    current_user_turn: int,
    db_session,
) -> dict:
    """执行 pending_action 中的换座操作。"""
    pending = session_scratchpad.get("pending_action", {})
    order_id = pending.get("order_id")
    target_seat = pending.get("target_seat")

    result = {
        "stage": "executing",
        "write_action_executed": False,
        "post_write_verification_passed": False,
        "tools_executed": [],
        "tools_blocked": [],
        "order_id": order_id,
        "expected_target_seat": target_seat,
        "verified_current_seat": None,
    }

    if pending.get("action_name") != "change_seat":
        result["stage"] = "verification_failed"
        result["blocked_reason"] = "pending action is not change_seat"
        return result

    if is_pending_action_expired(pending, current_user_turn):
        session_scratchpad["pending_action"] = None
        session_scratchpad["confirmation_state"] = "none"
        result["stage"] = "verification_failed"
        result["blocked_reason"] = "pending_action expired"
        result["pending_action_expired"] = True
        return result

    # Check user mentions different seat
    import re
    m = re.search(r'\b(\d{1,2}[A-Fa-f])\b', user_message)
    user_seat = m.group(1).upper() if m else None
    if user_seat and user_seat != target_seat:
        result["stage"] = "verification_failed"
        result["blocked_reason"] = f"user mentioned {user_seat} but pending target is {target_seat}"
        return result

    # Execute change_seat via executor
    session_scratchpad["seat_workflow_stage"] = "executing"
    exec_result = await executor_execute_tool(
        db_session, "change_seat",
        {"order_id": order_id, "target_seat": target_seat},
        intent_level="execute",
    )

    if exec_result.blocked_by_intent or exec_result.policy_passed is False:
        result["stage"] = "verification_failed"
        result["tools_blocked"].append("change_seat")
        result["blocked_reason"] = exec_result.policy_reason or "execution blocked"
        return result

    result["tools_executed"].append("change_seat")

    # Post-write verification
    verified, current_seat = await verify_order_seat(order_id, target_seat, db_session)

    if verified:
        result["write_action_executed"] = True
        result["post_write_verification_passed"] = True
        result["verified_current_seat"] = current_seat
        result["stage"] = "verified_success"
        session_scratchpad["pending_action"] = None
        session_scratchpad["confirmation_state"] = "none"
        session_scratchpad["action_proposal"] = None
        session_scratchpad["last_recommended_seat"] = None
        session_scratchpad["last_seat_options_summary"] = None
        session_scratchpad["last_seat"] = current_seat
        session_scratchpad["last_topic"] = "seat_changed"
        session_scratchpad["seat_workflow_stage"] = "verified_success"
    else:
        result["write_action_executed"] = False
        result["post_write_verification_passed"] = False
        result["verified_current_seat"] = current_seat
        result["stage"] = "verification_failed"
        session_scratchpad["seat_workflow_stage"] = "verification_failed"

    return result


# ═══════════════════════════════════════════════════════════════════════════════
# 3. verify_order_seat
# ═══════════════════════════════════════════════════════════════════════════════

async def verify_order_seat(order_id: str, expected_seat: str, db_session) -> tuple[bool, str | None]:
    """从 DB 验证当前座位是否符合预期。"""
    try:
        tool = TOOL_REGISTRY.get("get_order_info")
        if not tool:
            return False, None
        r = await tool.execute(db_session, order_id=order_id)
        if r.status != "ok" or not r.data:
            return False, None
        current = r.data.get("current_seat") if isinstance(r.data, dict) else None
        return (current == expected_seat), current
    except Exception:
        return False, None


# ═══════════════════════════════════════════════════════════════════════════════
# 4. is_pending_action_expired
# ═══════════════════════════════════════════════════════════════════════════════

def is_pending_action_expired(pending_action: dict, current_user_turn: int) -> bool:
    """Check if pending_action has expired (delegates to centralized checker)."""
    from app.agent.session_state import is_pending_expired
    return is_pending_expired(pending_action, current_user_turn)
