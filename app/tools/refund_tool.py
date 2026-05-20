"""退款计算和取消订单的工具。"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.tools.base import ToolBase, ToolResult, register_tool
from app.storage.models import Order, Refund
from pydantic import BaseModel


class CalculateRefundResult(BaseModel):
    order_id: str
    paid_amount: float
    refund_amount: float
    refund_rate: float


class CalculateRefundTool(ToolBase):
    name = "calculate_refund"
    description = "计算订单的退款金额。参数: order_id (string)。返回: order_id, paid_amount, refund_amount, refund_rate。退款规则：全额退款。"

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        order_id = kwargs.get("order_id", "")
        result = await db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()
        if not order:
            return ToolResult(status="error", message=f"订单 {order_id} 不存在")
        if order.status != "active":
            return ToolResult(status="error", message=f"订单 {order_id} 状态为 {order.status}，无法退款")
        refund_amount = order.paid_amount
        return ToolResult(
            status="ok",
            data=CalculateRefundResult(
                order_id=order.id,
                paid_amount=order.paid_amount,
                refund_amount=refund_amount,
                refund_rate=1.0,
            ).model_dump(),
        )


class CancelOrderResult(BaseModel):
    order_id: str
    new_status: str
    refund_id: str | None = None
    refund_amount: float


class CancelOrderTool(ToolBase):
    name = "cancel_order"
    description = "取消订单并退款。参数: order_id (string), confirm (bool, 必须为true)。返回: order_id, new_status, refund_id, refund_amount。"

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        order_id = kwargs.get("order_id", "")
        confirm = kwargs.get("confirm", False)
        if not confirm:
            return ToolResult(status="error", message="confirm 必须为 true")
        result = await db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()
        if not order:
            return ToolResult(status="error", message=f"订单 {order_id} 不存在")
        if order.status != "active":
            return ToolResult(status="error", message=f"订单状态为 {order.status}，无法取消")
        refund_amount = order.paid_amount
        order.status = "cancelled"
        refund = Refund(order_id=order.id, amount=refund_amount, status="completed")
        db.add(refund)
        await db.commit()
        await db.refresh(refund)
        return ToolResult(
            status="ok",
            data=CancelOrderResult(
                order_id=order.id,
                new_status="cancelled",
                refund_id=refund.id,
                refund_amount=refund_amount,
            ).model_dump(),
        )


calculate_refund_tool = CalculateRefundTool()
register_tool(calculate_refund_tool)
cancel_order_tool = CancelOrderTool()
register_tool(cancel_order_tool)
