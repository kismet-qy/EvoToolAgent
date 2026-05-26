"""Pending Manager — 集中管理 pending_action 生命周期。

消除散落在 router/runtime/workflow 中的过期判断。"""

from app.agent.session_state import (
    normalize_pending_action, create_pending_action,
    is_pending_expired as _is_pending_expired,
    set_pending_action, clear_pending_action,
    set_expired_pending_action,
)


# ── 读取 ──────────────────────────────────────────────────────────────────────

def get_pending(session: dict) -> dict | None:
    return session.get("pending_action")


def pending_created_turn(pending: dict) -> int:
    p = normalize_pending_action(pending)
    return p["created_user_turn"]


def pending_expires_after(pending: dict) -> int:
    p = normalize_pending_action(pending)
    return p["expires_after_user_turns"]


def is_pending_expired(session: dict, pending: dict | None = None) -> bool:
    p = pending or get_pending(session)
    if not p:
        return False
    current = session.get("current_user_turn", session.get("turn", 0))
    return _is_pending_expired(p, current)


# ── 清理 ──────────────────────────────────────────────────────────────────────

def clear_pending(session: dict, reason: str = "", keep_last: bool = True) -> dict | None:
    """清除 pending_action，可选保留副本供恢复使用。"""
    old = session.pop("pending_action", None)
    if old and keep_last:
        session["last_expired_pending_action"] = {
            "action": old.get("action", old.get("action_name", "")),
            "order_id": old.get("order_id"),
            "target_seat": old.get("target_seat"),
            "expired_reason": reason,
        }
        session["last_expired_pending_turn"] = session.get("turn", 0)
    session["confirmation_state"] = "none"
    return old


# ── 创建 ──────────────────────────────────────────────────────────────────────

def create_pending(
    session: dict, action: str, order_id: str | None,
    target_seat: str | None = None,
    source: str = "", expires_after: int = 3, payload: dict | None = None,
) -> dict:
    """创建统一的 pending_action。"""
    current_turn = session.get("current_user_turn", session.get("turn", 0))
    pending = create_pending_action(
        action=action,
        order_id=order_id or "",
        current_turn=current_turn,
        source=source,
        expires_after_user_turns=expires_after,
        target_seat=target_seat,
        payload=payload or {},
    )
    from app.agent.session_state import set_pending_action_with_focus
    set_pending_action_with_focus(session, pending)
    return pending


# ── 确认/拒绝判断 ─────────────────────────────────────────────────────────────

def can_execute_pending(normalized: dict, session: dict) -> tuple[bool, str]:
    """判断当前消息是否可以执行 pending_action。

    返回 (can_execute, reason)。

    条件:
    1. 必须是纯确认消息
    2. pending_action 存在
    3. pending 未过期
    """
    pending = get_pending(session)
    if not pending:
        return False, "no_pending_action"
    if not normalized.get("is_pure_confirmation", False):
        return False, "not_pure_confirmation"
    if is_pending_expired(session, pending):
        return False, "pending_expired"
    return True, "ok"


def handle_expired_pending_for_turn(session: dict) -> dict:
    """在当前 turn 开始时处理过期 pending。

    返回 info dict，调用方据此决定行为。
    """
    pending = get_pending(session)
    if not pending:
        return {"had_expired_pending": False, "cleared": False}

    if is_pending_expired(session, pending):
        # V2.12: Move expired pending from pending_action to expired_pending_action.
        # pending_action = valid active pending only.
        # expired_pending_action = recently expired, consumed by confirmation priority.
        from app.agent.session_state import set_expired_pending_action, clear_pending_action
        current_turn = session.get("current_user_turn", session.get("turn", 0))
        set_expired_pending_action(session, pending, current_turn)
        old = clear_pending_action(session)
        return {
            "had_expired_pending": True,
            "cleared": True,
            "expired_action": old.get("action", old.get("action_name", "")) if old else "",
            "expired_order_id": old.get("order_id") if old else None,
            "expired_target_seat": old.get("target_seat") if old else None,
        }
    return {"had_expired_pending": False, "cleared": False}


def try_recover_expired_pending(session: dict, normalized: dict) -> dict | None:
    """如果上一个 pending 过期了，当前消息可能是对过期操作的"重新发起"。

    返回 new pending dict 或 None。
    """
    last = session.get("last_expired_pending_action")
    if not last:
        return None
    last_turn = session.get("last_expired_pending_turn", 0)
    current_turn = session.get("turn", 0)
    # 仅当过期发生不久（1-2 轮内）时恢复
    if current_turn - last_turn > 2:
        session.pop("last_expired_pending_action", None)
        session.pop("last_expired_pending_turn", None)
        return None

    target_seat = normalized.get("target_seat")
    if target_seat and last.get("order_id"):
        # 用户提供了座位号 → 为同一个 order 创建新 pending
        new_pending = create_pending(
            session, last.get("action", "change_seat"),
            last.get("order_id"), target_seat,
            source="recovery_from_expired",
            expires_after=3,
        )
        # 清理恢复标记
        session.pop("last_expired_pending_action", None)
        session.pop("last_expired_pending_turn", None)
        return new_pending

    return None
