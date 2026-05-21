"""Policy Checker — 取消订单 / 换座前校验业务规则。"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.storage.models import Order, Flight, FlightSeat, Seat, Passenger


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


async def check_change_seat(db: AsyncSession, order_id: str, target_seat: str) -> PolicyResult:
    """检查换座的业务规则。"""
    # 1. 订单存在且 active
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        return PolicyResult(False, f"订单 {order_id} 不存在")
    if order.status != "active":
        return PolicyResult(False, f"订单状态为 {order.status}，不是 active")

    # 2. 航班未起飞
    result = await db.execute(select(Flight).where(Flight.id == order.flight_id))
    flight = result.scalar_one_or_none()
    if not flight:
        return PolicyResult(False, f"航班 {order.flight_id} 不存在")
    if flight.status != "scheduled":
        return PolicyResult(False, f"航班状态为 {flight.status}，不是 scheduled")

    # 3. target_seat 存在且可用
    result = await db.execute(
        select(FlightSeat).where(
            FlightSeat.flight_id == order.flight_id,
            FlightSeat.seat_no == target_seat,
        )
    )
    fs = result.scalar_one_or_none()
    if not fs:
        return PolicyResult(False, f"座位 {target_seat} 在航班 {order.flight_id} 中不存在")
    if fs.status == "blocked":
        return PolicyResult(False, f"座位 {target_seat} 已被锁定")
    if fs.status == "occupied" and fs.occupied_by_order_id != order_id:
        return PolicyResult(False, f"座位 {target_seat} 已被其他订单占用")

    # 4. 查询座位属性
    result = await db.execute(
        select(Seat).where(
            Seat.aircraft_id == flight.aircraft_id,
            Seat.seat_no == target_seat,
        )
    )
    seat = result.scalar_one_or_none()
    if not seat:
        return PolicyResult(False, f"座位 {target_seat} 配置不存在")

    # 5. exit row 检查
    if seat.is_exit_row:
        if order.passenger_id:
            result = await db.execute(select(Passenger).where(Passenger.id == order.passenger_id))
            passenger = result.scalar_one_or_none()
            if passenger and not passenger.is_exit_row_eligible:
                return PolicyResult(False, "乘客不符合紧急出口排座位条件")

    # 6. premium 检查
    if seat.is_premium and order.cabin_class != "premium":
        return PolicyResult(False, "普通舱乘客不能直接选择 premium 座位")

    return PolicyResult(True, "所有换座 policy 检查通过")
