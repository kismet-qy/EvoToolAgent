"""Order Resolver — 从用户消息和会话状态中解析订单引用。"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.storage.models import Order, Flight


async def resolve_order_reference(
    message: str,
    session_state: dict | None,
    db_session: AsyncSession,
) -> dict:
    """解析用户消息中引用的订单。

    返回:
        {
            resolved: bool,
            order_id: str | None,
            needs_clarification: bool,
            clarification_options: list[dict] | None,
            candidates: list[dict],
            reason: str,
        }
    """
    state = session_state or {}
    user_id = state.get("user_id", "user_001")
    last_order_id = state.get("last_order_id")

    # ── 1. 显式 order_id ──
    import re
    m = re.search(r'order_[a-zA-Z0-9_]+', message)
    if m:
        order_id = m.group(0)
        # 验证该订单存在且属于当前用户
        result = await db_session.execute(
            select(Order).where(Order.id == order_id, Order.user_id == user_id)
        )
        order = result.scalar_one_or_none()
        if order:
            return {
                "resolved": True,
                "order_id": order_id,
                "needs_clarification": False,
                "clarification_options": None,
                "candidates": [{"order_id": order.id, "flight_id": order.flight_id, "status": order.status}],
                "reason": f"消息中显式提及 {order_id}",
            }
        else:
            return {
                "resolved": False,
                "order_id": None,
                "needs_clarification": False,
                "clarification_options": None,
                "candidates": [],
                "reason": f"订单 {order_id} 不存在或不属于用户 {user_id}",
            }

    # ── 2. 指示代词引用（这票 / 那趟航班 / 刚才那个）──
    demonstrative_kw = ["这", "那", "刚才", "刚刚", "之前"]
    ticket_kw = ["票", "订单", "航班", "那个"]
    if any(kw in message for kw in demonstrative_kw) and any(kw in message for kw in ticket_kw):
        if last_order_id:
            result = await db_session.execute(select(Order).where(Order.id == last_order_id))
            order = result.scalar_one_or_none()
            if order:
                return {
                    "resolved": True,
                    "order_id": last_order_id,
                    "needs_clarification": False,
                    "clarification_options": None,
                    "candidates": [{"order_id": order.id, "flight_id": order.flight_id, "status": order.status}],
                    "reason": f"通过指示代词回指 last_order_id={last_order_id}",
                }

    # ── 3. 查询用户候选订单（active 或 upcoming）──
    result = await db_session.execute(
        select(Order, Flight).join(Flight, Order.flight_id == Flight.id)
        .where(Order.user_id == user_id, Order.status == "active", Flight.status == "scheduled")
        .order_by(Flight.departure_time)
    )
    rows = result.all()
    active_orders = [
        {
            "order_id": order.id,
            "flight_id": order.flight_id,
            "flight_no": flight.flight_no,
            "origin": flight.origin,
            "destination": flight.destination,
            "departure_time": str(flight.departure_time),
            "status": order.status,
            "current_seat": order.current_seat,
        }
        for order, flight in rows
    ]

    if len(active_orders) == 1:
        return {
            "resolved": True,
            "order_id": active_orders[0]["order_id"],
            "needs_clarification": False,
            "clarification_options": None,
            "candidates": active_orders,
            "reason": "用户仅有一个活跃订单，自动解析",
        }
    elif len(active_orders) > 1:
        return {
            "resolved": False,
            "order_id": None,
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
        }
    else:
        return {
            "resolved": False,
            "order_id": None,
            "needs_clarification": False,
            "clarification_options": None,
            "candidates": [],
            "reason": f"用户 {user_id} 没有活跃订单",
        }
