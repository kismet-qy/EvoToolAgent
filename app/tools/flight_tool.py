"""查询航班信息的工具。"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.tools.base import ToolBase, ToolResult, register_tool
from app.storage.models import Flight
from pydantic import BaseModel


class GetFlightInfoResult(BaseModel):
    flight_id: str
    flight_no: str
    origin: str
    destination: str
    departure_time: str
    status: str


class GetFlightInfoTool(ToolBase):
    name = "get_flight_info"
    description = "查询航班详细信息。参数: flight_id (string)。返回: flight_id, flight_no, origin, destination, departure_time, status。"

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        flight_id = kwargs.get("flight_id", "")
        result = await db.execute(select(Flight).where(Flight.id == flight_id))
        flight = result.scalar_one_or_none()
        if not flight:
            return ToolResult(status="error", message=f"航班 {flight_id} 不存在")
        return ToolResult(
            status="ok",
            data=GetFlightInfoResult(
                flight_id=flight.id,
                flight_no=flight.flight_no,
                origin=flight.origin,
                destination=flight.destination,
                departure_time=str(flight.departure_time),
                status=flight.status,
            ).model_dump(),
        )


get_flight_info_tool = GetFlightInfoTool()
register_tool(get_flight_info_tool)
