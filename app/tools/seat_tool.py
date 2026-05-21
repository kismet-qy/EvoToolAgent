"""座位查询和修改工具。"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.tools.base import ToolBase, ToolResult, register_tool
from app.storage.models import Order, Flight, FlightSeat, Seat, Passenger, Aircraft


# ── get_seat_map ────────────────────────────────────────────────────────────

class SeatMapItem(BaseModel):
    seat_no: str
    cabin_class: str
    is_window: bool
    is_aisle: bool
    is_exit_row: bool
    is_premium: bool
    status: str


class GetSeatMapResult(BaseModel):
    flight_id: str
    aircraft_model: str
    current_seat: str | None = None
    available_seats: list[str] = []
    occupied_seats: list[str] = []
    blocked_seats: list[str] = []
    seats: list[SeatMapItem] = []


class GetSeatMapTool(ToolBase):
    name = "get_seat_map"
    description = (
        "查询航班座位图。参数: flight_id (string) 或 order_id (string) 二选一。"
        "返回: flight_id, aircraft_model, current_seat (如果传 order_id), "
        "available/occupied/blocked 座位列表, 每个座位的属性 (window/aisle/exit_row/premium/cabin_class)。"
    )

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        flight_id = kwargs.get("flight_id", "")
        order_id = kwargs.get("order_id", "")

        if not flight_id and not order_id:
            return ToolResult(status="error", message="必须提供 flight_id 或 order_id")

        # 从 order_id 获取 flight_id
        current_seat = None
        if order_id and not flight_id:
            order_result = await db.execute(select(Order).where(Order.id == order_id))
            order = order_result.scalar_one_or_none()
            if not order:
                return ToolResult(status="error", message=f"订单 {order_id} 不存在")
            flight_id = order.flight_id
            current_seat = order.current_seat

        # 查询航班
        flight_result = await db.execute(select(Flight).where(Flight.id == flight_id))
        flight = flight_result.scalar_one_or_none()
        if not flight:
            return ToolResult(status="error", message=f"航班 {flight_id} 不存在")

        # 查询飞机型号
        aircraft_model = "Unknown"
        if flight.aircraft_id:
            ac_result = await db.execute(select(Aircraft).where(Aircraft.id == flight.aircraft_id))
            ac = ac_result.scalar_one_or_none()
            if ac:
                aircraft_model = ac.model

        # 查询座位图
        seat_map_result = await db.execute(
            select(FlightSeat, Seat).join(Seat, FlightSeat.seat_no == Seat.seat_no)
            .where(FlightSeat.flight_id == flight_id, Seat.aircraft_id == flight.aircraft_id)
            .order_by(Seat.seat_no)
        )
        rows = seat_map_result.all()

        available_seats: list[str] = []
        occupied_seats: list[str] = []
        blocked_seats: list[str] = []
        seats: list[SeatMapItem] = []

        for fs, seat in rows:
            item = SeatMapItem(
                seat_no=fs.seat_no,
                cabin_class=seat.cabin_class,
                is_window=seat.is_window,
                is_aisle=seat.is_aisle,
                is_exit_row=seat.is_exit_row,
                is_premium=seat.is_premium,
                status=fs.status,
            )
            seats.append(item)
            if fs.status == "available":
                available_seats.append(fs.seat_no)
            elif fs.status == "occupied":
                occupied_seats.append(fs.seat_no)
            elif fs.status == "blocked":
                blocked_seats.append(fs.seat_no)

        return ToolResult(
            status="ok",
            data=GetSeatMapResult(
                flight_id=flight_id,
                aircraft_model=aircraft_model,
                current_seat=current_seat,
                available_seats=available_seats,
                occupied_seats=occupied_seats,
                blocked_seats=blocked_seats,
                seats=[s.model_dump() for s in seats],
            ).model_dump(),
        )


# ── change_seat ─────────────────────────────────────────────────────────────

class ChangeSeatResult(BaseModel):
    success: bool
    old_seat: str | None = None
    new_seat: str | None = None
    order_id: str
    reason: str = ""


class ChangeSeatTool(ToolBase):
    name = "change_seat"
    description = (
        "修改订单座位。参数: order_id (string), target_seat (string)。"
        "返回: success, old_seat, new_seat, order_id, reason。"
        "注意: 此工具会修改数据库状态，必须经过 Policy Checker。"
    )

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        order_id = kwargs.get("order_id", "")
        target_seat = kwargs.get("target_seat", "")

        if not order_id or not target_seat:
            return ToolResult(status="error", message="必须提供 order_id 和 target_seat")

        # 防御性：查找订单
        order_result = await db.execute(select(Order).where(Order.id == order_id))
        order = order_result.scalar_one_or_none()
        if not order:
            return ToolResult(status="error", message=f"订单 {order_id} 不存在")

        old_seat = order.current_seat

        # 更新 flight_seat: 释放旧座位
        if old_seat:
            fs_result = await db.execute(
                select(FlightSeat).where(
                    FlightSeat.flight_id == order.flight_id,
                    FlightSeat.seat_no == old_seat,
                )
            )
            old_fs = fs_result.scalar_one_or_none()
            if old_fs:
                old_fs.status = "available"
                old_fs.occupied_by_order_id = None

        # 占用新座位
        fs_result2 = await db.execute(
            select(FlightSeat).where(
                FlightSeat.flight_id == order.flight_id,
                FlightSeat.seat_no == target_seat,
            )
        )
        new_fs = fs_result2.scalar_one_or_none()
        if not new_fs:
            return ToolResult(status="error", message=f"座位 {target_seat} 不存在于航班 {order.flight_id}")
        new_fs.status = "occupied"
        new_fs.occupied_by_order_id = order_id

        # 更新订单
        order.current_seat = target_seat
        await db.commit()

        return ToolResult(
            status="ok",
            data=ChangeSeatResult(
                success=True,
                old_seat=old_seat,
                new_seat=target_seat,
                order_id=order_id,
                reason=f"座位已从 {old_seat or '无'} 改为 {target_seat}",
            ).model_dump(),
        )


get_seat_map_tool = GetSeatMapTool()
register_tool(get_seat_map_tool)

change_seat_tool = ChangeSeatTool()
register_tool(change_seat_tool)
