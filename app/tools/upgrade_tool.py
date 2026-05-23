"""V2.2 升舱工具 — 查询升舱资格/选项/价格 + 执行升舱。"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.tools.base import ToolBase, ToolResult, register_tool
from app.storage.models import Order, Flight, FlightSeat, Seat


# ── 升舱价格表 ────────────────────────────────────────────────────────────────
_UPGRADE_PRICES = {
    ("economy", "premium_economy"): 300,
    ("economy", "business"): 800,
    ("premium_economy", "business"): 500,
}


# ── check_upgrade_eligibility ─────────────────────────────────────────────────

class UpgradeEligibilityResult(BaseModel):
    order_id: str
    current_cabin: str
    eligible: bool
    upgrade_options: list[dict]
    reason: str = ""


class CheckUpgradeEligibilityTool(ToolBase):
    name = "check_upgrade_eligibility"
    description = "查询订单升舱资格。参数: order_id (string)。返回: 当前舱位、是否可升舱、可选目标舱位列表。"

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        order_id = kwargs.get("order_id", "")
        result = await db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()
        if not order:
            return ToolResult(status="error", message=f"订单 {order_id} 不存在")
        if order.status != "active":
            return ToolResult(status="error", message=f"订单状态为 {order.status}，无法升舱")
        if order.cabin_class not in ("economy", "premium_economy"):
            return ToolResult(status="error", message=f"当前舱位 {order.cabin_class} 不支持升舱")

        options = []
        for (src, dst), price in _UPGRADE_PRICES.items():
            if src == order.cabin_class:
                options.append({"target_cabin": dst, "price_difference": price})

        if not options:
            return ToolResult(status="ok", data=UpgradeEligibilityResult(
                order_id=order_id, current_cabin=order.cabin_class,
                eligible=False, upgrade_options=[], reason="无可用的升级选项").model_dump())

        return ToolResult(status="ok", data=UpgradeEligibilityResult(
            order_id=order_id, current_cabin=order.cabin_class,
            eligible=True, upgrade_options=options, reason="").model_dump())


# ── get_upgrade_options ──────────────────────────────────────────────────────

class UpgradeOption(BaseModel):
    target_cabin: str
    price_difference: int
    available_seats: list[str]


class GetUpgradeOptionsResult(BaseModel):
    order_id: str
    flight_id: str
    current_cabin: str
    options: list[UpgradeOption]


class GetUpgradeOptionsTool(ToolBase):
    name = "get_upgrade_options"
    description = "获取升舱选项及可用座位。参数: order_id (string)。"

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        order_id = kwargs.get("order_id", "")
        result = await db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()
        if not order:
            return ToolResult(status="error", message=f"订单 {order_id} 不存在")

        options = []
        for (src, dst), price in _UPGRADE_PRICES.items():
            if src == order.cabin_class:
                avail = await _available_seats_in_cabin(db, order.flight_id, dst)
                options.append(UpgradeOption(
                    target_cabin=dst, price_difference=price,
                    available_seats=avail))

        return ToolResult(status="ok", data=GetUpgradeOptionsResult(
            order_id=order_id, flight_id=order.flight_id,
            current_cabin=order.cabin_class, options=[o.model_dump() for o in options]
        ).model_dump())


# ── execute_upgrade ──────────────────────────────────────────────────────────

class ExecuteUpgradeResult(BaseModel):
    success: bool
    order_id: str
    old_cabin: str
    new_cabin: str
    new_seat: str
    price_paid: int
    reason: str = ""


class ExecuteUpgradeTool(ToolBase):
    name = "execute_upgrade"
    description = "执行升舱。参数: order_id (string), target_cabin (string)。写操作，需 confirm。"
    _write_tool = True

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        order_id = kwargs.get("order_id", "")
        target_cabin = kwargs.get("target_cabin", "")

        result = await db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()
        if not order:
            return ToolResult(status="error", message=f"订单 {order_id} 不存在")
        if order.status != "active":
            return ToolResult(status="error", message=f"订单已 {order.status}，无法升舱")

        old_cabin = order.cabin_class
        price = _UPGRADE_PRICES.get((old_cabin, target_cabin))
        if price is None:
            return ToolResult(status="error", message=f"不支持从 {old_cabin} 升级到 {target_cabin}")

        avail = await _available_seats_in_cabin(db, order.flight_id, target_cabin)
        if not avail:
            return ToolResult(status="error", message=f"{target_cabin} 没有可用座位")

        new_seat = avail[0]

        # 释放旧座位
        if order.current_seat:
            fs_result = await db.execute(
                select(FlightSeat).where(
                    FlightSeat.flight_id == order.flight_id,
                    FlightSeat.seat_no == order.current_seat,
                ))
            old_fs = fs_result.scalar_one_or_none()
            if old_fs:
                old_fs.status = "available"
                old_fs.occupied_by_order_id = None

        # 占用新座位
        fs_result2 = await db.execute(
            select(FlightSeat).where(
                FlightSeat.flight_id == order.flight_id,
                FlightSeat.seat_no == new_seat,
            ))
        new_fs = fs_result2.scalar_one_or_none()
        if new_fs:
            new_fs.status = "occupied"
            new_fs.occupied_by_order_id = order_id

        order.cabin_class = target_cabin
        order.current_seat = new_seat
        await db.commit()

        return ToolResult(status="ok", data=ExecuteUpgradeResult(
            success=True, order_id=order_id, old_cabin=old_cabin,
            new_cabin=target_cabin, new_seat=new_seat, price_paid=price,
        ).model_dump())


# ── helpers ──────────────────────────────────────────────────────────────────

async def _available_seats_in_cabin(db: AsyncSession, flight_id: str, cabin_class: str) -> list[str]:
    result = await db.execute(
        select(FlightSeat, Seat).join(Seat, FlightSeat.seat_no == Seat.seat_no)
        .where(FlightSeat.flight_id == flight_id, FlightSeat.status == "available",
               Seat.cabin_class == cabin_class)
        .order_by(Seat.seat_no)
    )
    return [fs.seat_no for fs, _ in result.all()]


# ── register ─────────────────────────────────────────────────────────────────

check_upgrade_eligibility_tool = CheckUpgradeEligibilityTool()
register_tool(check_upgrade_eligibility_tool)

get_upgrade_options_tool = GetUpgradeOptionsTool()
register_tool(get_upgrade_options_tool)

execute_upgrade_tool = ExecuteUpgradeTool()
register_tool(execute_upgrade_tool)
