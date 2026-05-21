"""Workflow Router — task_type 优先，keyword 仅作 fallback。"""
from dataclasses import dataclass, field


@dataclass
class WorkflowRoute:
    workflow_name: str
    allowed_tool_names: list[str]
    sensitive_tool_names: list[str] = field(default_factory=list)
    route_reason: str = ""


STATE_CHANGING_TOOLS = {"cancel_order", "change_seat"}

_SEAT_PATTERNS = ["座", "seat", "靠窗", "靠过道", "过道", "窗边", "换到", "换座", "seat_map", "座位"]
_REFUND_KW = ["退款", "退票", "取消", "能退多少", "可退", "退多少钱", "退掉", "不想要", "撤销", "refund"]
_ORDER_FLIGHT_KW = ["订单", "order", "航班", "flight"]


def _route_by_task_type(tt: str, intent: str) -> WorkflowRoute | None:
    """task_type 精确匹配。返回 None 表示 task_type 未知，需 fallback。"""
    if tt in ("order_query", "order_lookup", "flight_query", "flight_lookup"):
        return WorkflowRoute(
            workflow_name="order_flight_workflow",
            allowed_tool_names=["get_order_info", "get_flight_info"],
            sensitive_tool_names=[],
            route_reason=f"task_type={tt}",
        )
    if tt in ("refund_inquiry", "cancel_order"):
        tools = ["get_order_info", "get_flight_info", "calculate_refund"]
        if intent == "execute" and tt == "cancel_order":
            tools.append("cancel_order")
        return WorkflowRoute(
            workflow_name="refund_cancel_workflow",
            allowed_tool_names=tools,
            sensitive_tool_names=["cancel_order"],
            route_reason=f"task_type={tt}",
        )
    if tt in ("seat_query", "change_seat", "seat_change"):
        tools = ["get_order_info", "get_flight_info", "get_seat_map"]
        if intent == "execute" and tt == "change_seat":
            tools.append("change_seat")
        return WorkflowRoute(
            workflow_name="seat_workflow",
            allowed_tool_names=tools,
            sensitive_tool_names=["change_seat"],
            route_reason=f"task_type={tt}",
        )
    return None


def _route_by_keywords(msg: str, intent: str) -> WorkflowRoute:
    """keyword fallback：当 task_type 未知时使用。"""
    if any(p in msg for p in _SEAT_PATTERNS):
        tools = ["get_order_info", "get_flight_info", "get_seat_map"]
        return WorkflowRoute(
            workflow_name="seat_workflow",
            allowed_tool_names=tools,
            sensitive_tool_names=["change_seat"],
            route_reason="seat keyword matched (no task_type)",
        )
    if any(kw in msg for kw in _REFUND_KW):
        tools = ["get_order_info", "get_flight_info", "calculate_refund"]
        return WorkflowRoute(
            workflow_name="refund_cancel_workflow",
            allowed_tool_names=tools,
            sensitive_tool_names=["cancel_order"],
            route_reason="refund/cancel keyword matched (no task_type)",
        )
    if any(kw in msg.lower() for kw in _ORDER_FLIGHT_KW):
        return WorkflowRoute(
            workflow_name="order_flight_workflow",
            allowed_tool_names=["get_order_info", "get_flight_info"],
            sensitive_tool_names=[],
            route_reason="order/flight keyword matched (no task_type)",
        )
    # default fallback
    tools = ["get_order_info", "get_flight_info", "get_seat_map"]
    if intent == "execute":
        tools.extend(["calculate_refund", "cancel_order", "change_seat"])
    elif intent == "need_confirmation":
        tools.append("calculate_refund")
    return WorkflowRoute(
        workflow_name="default_agent_workflow",
        allowed_tool_names=tools,
        sensitive_tool_names=["cancel_order", "change_seat"],
        route_reason="no pattern matched",
    )


def select_workflow(
    message: str = "",
    task_type: str | None = None,
    intent_level: str | None = None,
    category: str | None = None,
) -> WorkflowRoute:
    """task_type 优先路由；未知时 fallback 到 keyword 匹配。"""
    tt = (task_type or "").lower()
    intent = intent_level or "execute"
    msg = message or ""

    route = _route_by_task_type(tt, intent)
    if route is not None:
        return route
    return _route_by_keywords(msg, intent)
