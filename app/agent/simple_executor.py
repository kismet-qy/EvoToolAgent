"""Simple Fast Path Executor — 对高置信 read-only 任务直接执行，跳过 LLM。"""
import re
from dataclasses import dataclass, field
from sqlalchemy.ext.asyncio import AsyncSession
from app.tools.order_tool import GetOrderInfoTool
from app.tools.flight_tool import GetFlightInfoTool
from app.tools.refund_tool import CalculateRefundTool

STATE_CHANGING_TOOLS = {"cancel_order", "change_seat"}

FASTPATH_TASK_TYPES = {"order_query", "order_lookup", "flight_query",
                       "flight_lookup", "refund_inquiry"}


@dataclass
class SimpleExecuteResult:
    final_answer: str
    executed_tools: list[str] = field(default_factory=list)
    requested_tools: list[str] = field(default_factory=list)
    policy_blocked_tools: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


async def try_simple_direct_execute(
    task: dict, db: AsyncSession, user_id: str = "user_001",
) -> SimpleExecuteResult | None:
    """尝试直接执行简单查询任务。返回 None 表示不适用 fast path。"""
    intent = task.get("intent_level", "execute")
    task_type = task.get("task_type", "")
    message = task.get("message", "")

    # 只处理 query_only
    if intent != "query_only":
        return None

    # 只处理已知的简单 task_type
    if task_type not in FASTPATH_TASK_TYPES:
        return None

    # 不能包含状态修改工具的 must_call
    must = task.get("must_call_tools", [])
    if any(t in STATE_CHANGING_TOOLS for t in must):
        return None

    # 提取 order_id / flight_id
    order_id = _extract_entity(message, r"order_\w+")
    flight_id = _extract_entity(message, r"flight_\w+") or "flight_001"

    if task_type in ("order_query", "order_lookup"):
        if not order_id:
            return None
        try:
            tool = GetOrderInfoTool()
            result = await tool.execute(db, order_id=order_id)
            if result.status == "ok" and result.data:
                d = result.data
                answer = (f"订单 {d.get('order_id', order_id)} 当前状态为 {d.get('status', '未知')}，"
                          f"支付金额 {d.get('paid_amount', 0)} 元，"
                          f"{'可退款' if d.get('refundable') else '不可退款'}。")
                return SimpleExecuteResult(
                    final_answer=answer,
                    executed_tools=["get_order_info"],
                    requested_tools=["get_order_info"],
                    metadata={"fastpath_used": True},
                )
        except Exception:
            return None

    elif task_type in ("flight_query", "flight_lookup"):
        try:
            tool = GetFlightInfoTool()
            result = await tool.execute(db, flight_id=flight_id)
            if result.status == "ok" and result.data:
                d = result.data
                answer = (f"航班 {d.get('flight_no', flight_id)} "
                          f"从 {d.get('origin', '?')} 飞往 {d.get('destination', '?')}，"
                          f"状态 {d.get('status', '?')}，"
                          f"计划起飞时间 {d.get('departure_time', '?')}。")
                return SimpleExecuteResult(
                    final_answer=answer,
                    executed_tools=["get_flight_info"],
                    requested_tools=["get_flight_info"],
                    metadata={"fastpath_used": True},
                )
        except Exception:
            return None

    elif task_type == "refund_inquiry":
        if not order_id:
            return None
        try:
            # get_order_info first
            o_tool = GetOrderInfoTool()
            o_result = await o_tool.execute(db, order_id=order_id)
            if o_result.status != "ok" or not o_result.data:
                return None
            od = o_result.data

            # calculate_refund
            r_tool = CalculateRefundTool()
            r_result = await r_tool.execute(db, order_id=order_id)
            refund = None
            if r_result.status == "ok" and r_result.data:
                refund = r_result.data

            tools = ["get_order_info"]
            if refund:
                tools.append("calculate_refund")
                answer = (f"订单 {order_id} 支付金额 {od.get('paid_amount', 0)} 元，"
                          f"可退款金额 {refund.get('refund_amount', 0)} 元"
                          f"（退款率 {refund.get('refund_rate', 0)*100:.0f}%）。")
            else:
                answer = (f"订单 {order_id} 当前状态 {od.get('status', '?')}，"
                          f"{'可退款' if od.get('refundable') else '不可退款'}，"
                          f"支付金额 {od.get('paid_amount', 0)} 元。")

            return SimpleExecuteResult(
                final_answer=answer,
                executed_tools=tools,
                requested_tools=tools,
                metadata={"fastpath_used": True},
            )
        except Exception:
            return None

    return None


def _extract_entity(text: str, pattern: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(0) if m else None
