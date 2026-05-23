"""V2.2 航班查询工具 — get_flight_info + get_flight_status。"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.tools.base import ToolBase, ToolResult, register_tool
from app.storage.models import Flight, Order
from pydantic import BaseModel


class GetFlightInfoResult(BaseModel):
    flight_id: str
    flight_no: str
    origin: str
    destination: str
    departure_time: str
    arrival_time: str = ""
    status: str
    delay_minutes: int = 0
    terminal: str = ""
    gate: str = ""
    aircraft_type: str = ""


class GetFlightInfoTool(ToolBase):
    name = "get_flight_info"
    description = (
        "查询航班详细信息。参数: flight_id (string) 或 order_id (string) 或 flight_no (string)。"
        "返回: flight_id, flight_no, origin, destination, departure_time, arrival_time, status, delay_minutes, terminal, gate, aircraft_type。"
    )

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        flight_id = kwargs.get("flight_id", "")
        order_id = kwargs.get("order_id", "")
        flight_no = kwargs.get("flight_no", "")

        # Resolve from order_id if provided
        if order_id and not flight_id:
            r = await db.execute(select(Order).where(Order.id == order_id))
            order = r.scalar_one_or_none()
            if order:
                flight_id = order.flight_id

        # Resolve from flight_no if provided
        if flight_no and not flight_id:
            r = await db.execute(select(Flight).where(Flight.flight_no == flight_no))
            f = r.scalar_one_or_none()
            if f:
                flight_id = f.id

        if not flight_id:
            return ToolResult(status="error", message="必须提供 flight_id、order_id 或 flight_no")

        result = await db.execute(select(Flight).where(Flight.id == flight_id))
        flight = result.scalar_one_or_none()
        if not flight:
            return ToolResult(status="error", message=f"航班 {flight_id} 不存在")

        return ToolResult(status="ok", data=_build_result(flight).model_dump())


class GetFlightStatusTool(ToolBase):
    name = "get_flight_status"
    description = (
        "查询航班状态（延误/准点等）。参数: flight_id (string) 或 order_id (string) 或 flight_no (string)。"
        "返回: 同 get_flight_info 的全部字段。"
    )

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        # Delegate to same query logic
        tool = GetFlightInfoTool()
        return await tool.execute(db, **kwargs)


def _build_result(flight: Flight) -> GetFlightInfoResult:
    return GetFlightInfoResult(
        flight_id=flight.id,
        flight_no=flight.flight_no,
        origin=flight.origin,
        destination=flight.destination,
        departure_time=str(flight.departure_time) if flight.departure_time else "",
        arrival_time=str(flight.arrival_time) if flight.arrival_time else "",
        status=flight.status,
        delay_minutes=flight.delay_minutes or 0,
        terminal=flight.terminal or "",
        gate=flight.gate or "",
        aircraft_type=flight.aircraft_type or "",
    )


get_flight_info_tool = GetFlightInfoTool()
register_tool(get_flight_info_tool)

get_flight_status_tool = GetFlightStatusTool()
register_tool(get_flight_status_tool)
