"""Policy Checker — 取消订单前校验业务规则。"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.storage.models import Order, Flight


class PolicyResult:
    def __init__(self, passed: bool, reason: str = ""):
        self.passed = passed
        self.reason = reason


async def check_cancel_order(db: AsyncSession, order_id: str, confirm: bool) -> PolicyResult:
    """检查取消订单的 5 条业务规则。"""
    if not confirm:
        return PolicyResult(False, "confirm 必须为 true")

    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        return PolicyResult(False, f"订单 {order_id} 不存在")
    if order.status != "active":
        return PolicyResult(False, f"订单状态为 {order.status}，不是 active")

    result = await db.execute(select(Flight).where(Flight.id == order.flight_id))
    flight = result.scalar_one_or_none()
    if not flight:
        return PolicyResult(False, f"航班 {order.flight_id} 不存在")
    if flight.status != "scheduled":
        return PolicyResult(False, f"航班状态为 {flight.status}，不是 scheduled")
    if not order.refundable:
        return PolicyResult(False, "订单不可退款")
    if order.paid_amount < 0:
        return PolicyResult(False, f"退款金额 {order.paid_amount} 不能为负数")

    return PolicyResult(True, "所有 policy 检查通过")
