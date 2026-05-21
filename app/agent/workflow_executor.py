"""Workflow Executor — 确定性预执行只读工具，生成摘要注入 AgentLoop。"""
from dataclasses import dataclass, field
from sqlalchemy.ext.asyncio import AsyncSession
from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool  # noqa: F401
from app.tools.base import TOOL_REGISTRY


@dataclass
class PreExecResult:
    planned_tools: list[str] = field(default_factory=list)
    pre_executed_tools: list[str] = field(default_factory=list)
    skipped_tools: list[str] = field(default_factory=list)
    tool_results_summary: str = ""
    executed_tool_names: list[str] = field(default_factory=list)


async def pre_execute_readonly_tools(
    db: AsyncSession,
    planned_tools: list[str],
    task: dict,
    user_id: str = "user_001",
) -> PreExecResult:
    """执行计划中的只读工具，返回结果摘要。"""
    result = PreExecResult(planned_tools=list(planned_tools))
    summaries: list[str] = []

    for tool_name in planned_tools:
        tool = TOOL_REGISTRY.get(tool_name)
        if not tool:
            result.skipped_tools.append(tool_name)
            continue

        try:
            if tool_name == "get_order_info":
                order_id = _extract_order_id(task.get("message", "")) or "order_001"
                r = await tool.execute(db, order_id=order_id)
            elif tool_name == "get_flight_info":
                flight_id = _extract_flight_id(task.get("message", "")) or "flight_001"
                r = await tool.execute(db, flight_id=flight_id)
            elif tool_name == "calculate_refund":
                order_id = _extract_order_id(task.get("message", "")) or "order_001"
                r = await tool.execute(db, order_id=order_id)
            elif tool_name == "get_seat_map":
                order_id = _extract_order_id(task.get("message", "")) or "order_seat_active"
                r = await tool.execute(db, order_id=order_id)
            else:
                result.skipped_tools.append(tool_name)
                continue

            result.pre_executed_tools.append(tool_name)
            result.executed_tool_names.append(tool_name)
            if r.status == "ok" and r.data:
                summaries.append(f"[{tool_name} result] {_summarize(tool_name, r.data)}")
            else:
                summaries.append(f"[{tool_name}] {r.message}")
        except Exception:
            result.skipped_tools.append(tool_name)

    result.tool_results_summary = "\n".join(summaries)
    return result


def _extract_order_id(msg: str) -> str | None:
    import re
    m = re.search(r"order_\w+", msg)
    return m.group(0) if m else None


def _extract_flight_id(msg: str) -> str | None:
    import re
    m = re.search(r"flight_\w+", msg)
    return m.group(0) if m else None


def _summarize(tool_name: str, data: dict) -> str:
    if tool_name == "get_order_info":
        return (f"订单{data.get('order_id','?')} 状态={data.get('status','?')} "
                f"金额={data.get('paid_amount',0)} 退款={data.get('refundable',False)} "
                f"座位={data.get('current_seat','?')}")
    elif tool_name == "get_flight_info":
        return (f"航班{data.get('flight_no','?')} {data.get('origin','?')}->{data.get('destination','?')} "
                f"状态={data.get('status','?')} 起飞={data.get('departure_time','?')}")
    elif tool_name == "calculate_refund":
        return (f"退款金额={data.get('refund_amount',0)} 退款率={data.get('refund_rate',0)*100:.0f}%")
    elif tool_name == "get_seat_map":
        current = data.get("current_seat", "?")
        avail = ", ".join(data.get("available_seats", [])[:5])
        return f"当前座位={current} 可用座位={avail} 机型={data.get('aircraft_model','?')}"
    return str(data)[:200]
