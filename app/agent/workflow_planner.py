"""Workflow Planner — 根据 route 构建确定性工具执行计划。"""
from app.agent.workflow_router import WorkflowRoute

READ_ONLY_TOOLS = {"get_order_info", "get_flight_info", "calculate_refund", "get_seat_map"}
SENSITIVE_TOOLS = {"cancel_order", "change_seat"}


def build_tool_plan(task: dict, route: WorkflowRoute) -> list[str]:
    """返回应预执行的只读工具列表。敏感工具永远不在此列表中。"""
    intent = task.get("intent_level", "execute")
    tt = task.get("task_type", "")
    wf = route.workflow_name
    planned: list[str] = []

    if wf == "order_flight_workflow":
        planned = ["get_order_info", "get_flight_info"]

    elif wf == "refund_cancel_workflow":
        planned = ["get_order_info", "get_flight_info", "calculate_refund"]

    elif wf == "seat_workflow":
        planned = ["get_order_info", "get_flight_info", "get_seat_map"]

    elif wf == "default_agent_workflow":
        planned = ["get_order_info", "get_flight_info", "calculate_refund", "get_seat_map"]

    # Ensure all tools are read-only and in allowed_tool_names
    allowed = set(route.allowed_tool_names)
    planned = [t for t in planned if t in READ_ONLY_TOOLS and t in allowed]

    return planned
