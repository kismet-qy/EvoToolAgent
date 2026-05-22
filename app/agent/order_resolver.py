"""Order Resolver — V2.0.3: 支持 memory_context 和 normalized_order_id。

解析优先级:
1. normalized_order_id（来自 normalizer，含变形归一如 order001→order_001）
2. 显式 explicit_order_id
3. 隐式指示代词引用（这票/那趟航班/刚才那个）+ session_state.last_order_id
4. memory_context.recent_order_id（需 DB 验证）
5. 用户仅有一个活跃订单 → 自动解析
6. 多个候选 → needs_clarification
7. 无候选 → unresolved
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
    last_order_id = state.get("last_order_id")
    mem_order_id = mem.get("recent_order_id")

    import re

    # ── 1a. normalized_order_id（来自 normalizer 变形归一如 order001→order_001）──
    # 此字段由 input_normalizer 预先提取，这里直接从 message 中二次提取以确保一致性
    normalized_id = _extract_normalized_order_id(message)

    if normalized_id:
        result = await db_session.execute(
            select(Order).where(Order.id == normalized_id, Order.user_id == user_id)
        )
        order = result.scalar_one_or_none()
        if order:
            return _resolved(normalized_id, order, f"normalized order_id {normalized_id}")
        else:
            return _unresolved(f"订单 {normalized_id} 不存在或不属于用户 {user_id}")

    # ── 1b. 显式 order_id ──
    m = re.search(r'order_[a-zA-Z0-9_]+', message)
    if m:
        order_id = m.group(0)
        result = await db_session.execute(
            select(Order).where(Order.id == order_id, Order.user_id == user_id)
        )
        order = result.scalar_one_or_none()
        if order:
            return _resolved(order_id, order, f"消息中显式提及 {order_id}")
        else:
            return _unresolved(f"订单 {order_id} 不存在或不属于用户 {user_id}")

    # ── 2. 指示代词引用 + session_state ──
    demonstrative = ["这", "那", "刚才", "刚刚", "之前"]
    ticket = ["票", "订单", "航班", "那个"]
    if any(kw in message for kw in demonstrative) and any(kw in message for kw in ticket):
        if last_order_id:
            result = await db_session.execute(select(Order).where(Order.id == last_order_id))
            order = result.scalar_one_or_none()
            if order:
                return _resolved(last_order_id, order, f"指示代词回指 last_order_id={last_order_id}")

    # ── 3. memory_context.recent_order_id（需 DB 验证）──
    if mem_order_id and mem_order_id != last_order_id:
        result = await db_session.execute(
            select(Order).where(Order.id == mem_order_id, Order.user_id == user_id)
        )
        order = result.scalar_one_or_none()
        if order and order.status == "active":
            return _resolved(mem_order_id, order, f"memory_context.recent_order_id={mem_order_id}，DB 验证通过")

    # ── 4. 隐式引用（"我的航班"/"我的票"等）+ session/memory ──
    implicit_kw = ["我的航班", "我的票", "我的订单", "我那张票", "我这票",
                   "这张票", "那趟航班", "刚才那个", "我的", "我这"]
    if any(kw in message for kw in implicit_kw):
        # Priority: session > memory
        candidate = last_order_id or mem_order_id
        if candidate:
            result = await db_session.execute(select(Order).where(Order.id == candidate))
            order = result.scalar_one_or_none()
            if order:
                return _resolved(candidate, order, f"隐式引用回指 order_id={candidate}")

    # ── 5. 用户候选订单查询 ──
    result = await db_session.execute(
        select(Order, Flight).join(Flight, Order.flight_id == Flight.id)
        .where(Order.user_id == user_id, Order.status == "active", Flight.status == "scheduled")
        .order_by(Flight.departure_time)
    )
    rows = result.all()
    active_orders = [
        {
            "order_id": order.id, "flight_id": order.flight_id,
            "flight_no": flight.flight_no, "origin": flight.origin,
            "destination": flight.destination,
            "departure_time": str(flight.departure_time),
            "status": order.status, "current_seat": order.current_seat,
        }
        for order, flight in rows
    ]

    if len(active_orders) == 1:
        return _resolved(active_orders[0]["order_id"], None, "用户仅有一个活跃订单，自动解析",
                         candidates=active_orders)
    elif len(active_orders) > 1:
        return {
            "resolved": False, "order_id": None,
            "needs_clarification": True,
            "clarification_options": [
                {
                    "order_id": o["order_id"],
                    "label": f"{o['flight_no']} {o['origin']}→{o['destination']} ({o['departure_time'][:10]}) 座位{o.get('current_seat', '无')}",
                }
                for o in active_orders
            ],
            "candidates": active_orders,
            "reason": f"用户有 {len(active_orders)} 个活跃订单，需用户明确指定",
            "memory_used": bool(mem.get("recent_order_id")),
        }
    else:
        return _unresolved(f"用户 {user_id} 没有活跃订单")


# ═══════════════════════════════════════════════════════════════════════════════
# helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_normalized_order_id(message: str) -> str | None:
    """从消息中提取并归一化 order ID。

    支持: order001, order 001, order-001, ORDER001 → order_001
    """
    import re
    m = re.search(r'order[\s\-_]*(\w+)', message, re.IGNORECASE)
    if m:
        suffix = m.group(1).lower()
        return f"order_{suffix}"
    return None


def _resolved(order_id, order, reason, candidates=None):
    cand = candidates or ([{"order_id": order.id, "flight_id": order.flight_id, "status": order.status}] if order else [])
    return {
        "resolved": True, "order_id": order_id,
        "needs_clarification": False, "clarification_options": None,
        "candidates": cand, "reason": reason, "memory_used": "memory_context" in reason,
    }


def _unresolved(reason):
    return {
        "resolved": False, "order_id": None,
        "needs_clarification": False, "clarification_options": None,
        "candidates": [], "reason": reason, "memory_used": False,
    }
