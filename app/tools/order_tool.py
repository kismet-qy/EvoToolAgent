"""查询订单信息的工具。"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.tools.base import ToolBase, ToolResult, register_tool
from app.storage.models import Order
from pydantic import BaseModel


class GetOrderInfoResult(BaseModel):
    order_id: str
    user_id: str
    flight_id: str
    status: str
    paid_amount: float
    refundable: bool
    current_seat: str | None = None
    cabin_class: str = "economy"


class GetOrderInfoTool(ToolBase):
    name = "get_order_info"
    description = "查询订单详细信息。参数: order_id (string)。返回: order_id, user_id, flight_id, status, paid_amount, refundable, current_seat, cabin_class。"

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        order_id = kwargs.get("order_id", "")
        result = await db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()
        if not order:
            return ToolResult(status="error", message=f"订单 {order_id} 不存在")
        return ToolResult(
            status="ok",
            data=GetOrderInfoResult(
                order_id=order.id,
                user_id=order.user_id,
                flight_id=order.flight_id,
                status=order.status,
                paid_amount=order.paid_amount,
                refundable=order.refundable,
                current_seat=order.current_seat,
                cabin_class=order.cabin_class,
            ).model_dump(),
        )


get_order_info_tool = GetOrderInfoTool()
register_tool(get_order_info_tool)
