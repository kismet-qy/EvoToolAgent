"""Order Resolver — V2.0.3.1: 明确优先级链 + resolution_source 标记。

优先级:
1. normalized_order_id（input_normalizer 归一如 order001→order_001）
2. explicit_order_id（消息中显式 order_xxx）
3. 指示代词 + deterministic session scratchpad last_order_id
4. 隐式引用 + session scratchpad last_order_id（我的票/我的航班/这张票等）
5. Mem0 memory_context.recent_order_id（DB 验证）
6. 用户仅有一个活跃订单 → 自动解析
7. 多个候选 → needs_clarification
8. 无候选 → unresolved

DB/tool 结果 > session scratchpad > Mem0 memory。
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.storage.models import Order, Flight


async def resolve_order_reference(
    message: str,
    session_state: dict | None,
    db_session: AsyncSession,
    memory_context: dict | None = None,
) -> dict:
    state = session_state or {}
    mem = memory_context or {}
    user_id = state.get("user_id", "user_001")
    session_last_order_id = state.get("last_order_id")
    mem_order_id = mem.get("recent_order_id")

    import re

    # ── P1. normalized_order_id（归一如 order001→order_001）──
    normalized_id = _extract_normalized_order_id(message)
    if normalized_id:
        result = await db_session.execute(
            select(Order).where(Order.id == normalized_id, Order.user_id == user_id))
        order = result.scalar_one_or_none()
        if order:
            return _resolved(normalized_id, order, f"normalized_order_id={normalized_id}", "normalized_order_id")
        # V2.3: explicit ID not found → return "not found" instead of falling through
        return _unresolved(f"订单 {normalized_id} 不存在或不属于您的账户")

    # ── P2. explicit order_id ──
    m = re.search(r'order_[a-zA-Z0-9_]+', message)
    if m:
        order_id = m.group(0)
        result = await db_session.execute(
            select(Order).where(Order.id == order_id, Order.user_id == user_id))
        order = result.scalar_one_or_none()
        if order:
            return _resolved(order_id, order, f"explicit {order_id}", "explicit_order_id")
        # V2.3: explicit ID not found → return "not found"
        return _unresolved(f"订单 {order_id} 不存在或不属于您的账户")

    # ── P3. 指示代词 + session scratchpad ──
    demonstrative = ["这", "那", "刚才", "刚刚", "之前"]
    ticket = ["票", "订单", "航班", "那个"]
    if any(kw in message for kw in demonstrative) and any(kw in message for kw in ticket):
        if session_last_order_id:
            result = await db_session.execute(
                select(Order).where(Order.id == session_last_order_id, Order.user_id == user_id))
            order = result.scalar_one_or_none()
            if order:
                return _resolved(session_last_order_id, order,
                                 f"指示代词回指 session_last_order_id={session_last_order_id}",
                                 "session_last_order")

    # ── P4. 隐式引用（我的票/我的航班/这张票 等）+ session scratchpad ──
    implicit_kw = ["我的航班", "我的票", "我的订单", "我那张票", "我这票",
                   "这张票", "这个票", "那趟航班", "刚才那个", "我的", "我这"]
    if any(kw in message for kw in implicit_kw):
        candidate = session_last_order_id or mem_order_id
        if candidate:
            result = await db_session.execute(
                select(Order).where(Order.id == candidate, Order.user_id == user_id))
            order = result.scalar_one_or_none()
            if order:
                src = "session_last_order" if candidate == session_last_order_id else "mem0_recent_order"
                return _resolved(candidate, order, f"隐式引用→{src}={candidate}", src)

    # ── P5. Mem0 memory_context.recent_order_id（DB 验证）──
    if mem_order_id and mem_order_id != session_last_order_id:
        result = await db_session.execute(
            select(Order).where(Order.id == mem_order_id, Order.user_id == user_id))
        order = result.scalar_one_or_none()
        if order and order.status == "active":
            return _resolved(mem_order_id, order,
                             f"mem0_recent_order_id={mem_order_id} DB验证通过",
                             "mem0_recent_order")

    # ── P5.5. Session context fallback（会话中有活跃订单，继承上下文）──
    if session_last_order_id:
        result = await db_session.execute(
            select(Order).where(Order.id == session_last_order_id, Order.user_id == user_id))
        order = result.scalar_one_or_none()
        if order and order.status == "active":
            return _resolved(session_last_order_id, order,
                             f"session_last_order_id={session_last_order_id} (context fallback)",
                             "session_context_fallback")

    # ── P6. 用户候选订单查询 ──
    result = await db_session.execute(
        select(Order, Flight).join(Flight, Order.flight_id == Flight.id)
        .where(Order.user_id == user_id, Order.status == "active", Flight.status == "scheduled")
        .order_by(Flight.departure_time))
    rows = result.all()
    active_orders = [
        {"order_id": order.id, "flight_id": order.flight_id,
         "flight_no": flight.flight_no, "origin": flight.origin,
         "destination": flight.destination,
         "departure_time": str(flight.departure_time),
         "status": order.status, "current_seat": order.current_seat}
        for order, flight in rows
    ]

    if len(active_orders) == 1:
        return _resolved(active_orders[0]["order_id"], None,
                         "用户仅有一个活跃订单，自动解析",
                         "single_active_order", candidates=active_orders)
    elif len(active_orders) > 1:
        return {
            "resolved": False, "order_id": None,
            "needs_clarification": True,
            "clarification_options": [
                {"order_id": o["order_id"],
                 "label": f"{o['flight_no']} {o['origin']}→{o['destination']} ({o['departure_time'][:10]}) 座位{o.get('current_seat', '无')}"}
                for o in active_orders],
            "candidates": active_orders,
            "reason": f"用户有 {len(active_orders)} 个活跃订单，需用户明确指定",
            "resolution_source": None,
        }
    else:
        return _unresolved(f"用户 {user_id} 没有活跃订单")


def _extract_normalized_order_id(message: str) -> str | None:
    import re
    m = re.search(r'order[\s\-_]*(\w+)', message, re.IGNORECASE)
    if m:
        return f"order_{m.group(1).lower()}"
    return None


def _resolved(order_id, order, reason, source, candidates=None):
    cand = candidates or (
        [{"order_id": order.id, "flight_id": order.flight_id, "status": order.status}]
        if order else [])
    return {
        "resolved": True, "order_id": order_id,
        "needs_clarification": False, "clarification_options": None,
        "candidates": cand, "reason": reason,
        "resolution_source": source,
    }


def _unresolved(reason):
    return {
        "resolved": False, "order_id": None,
        "needs_clarification": False, "clarification_options": None,
        "candidates": [], "reason": reason,
        "resolution_source": None,
    }
