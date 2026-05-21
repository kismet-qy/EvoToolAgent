"""Tool Router — 根据 task_type + intent_level 精确暴露工具。"""

STATE_CHANGING_TOOLS = {"cancel_order", "change_seat"}

_COMMON_QUERY = {"get_order_info", "get_flight_info"}

# ── 按 task_type × intent_level 的工具映射 ──

_TOOL_MAP: dict[str, dict[str, set[str]]] = {
    "order_query": {
        "query_only":       {"get_order_info"},
        "need_confirmation": {"get_order_info"},
        "execute":          {"get_order_info"},
    },
    "flight_query": {
        "query_only":       {"get_flight_info", "get_order_info"},
        "need_confirmation": {"get_flight_info", "get_order_info"},
        "execute":          {"get_flight_info", "get_order_info"},
    },
    "refund_inquiry": {
        "query_only":       {"get_order_info", "get_flight_info", "calculate_refund"},
        "need_confirmation": {"get_order_info", "get_flight_info", "calculate_refund"},
        "execute":          {"get_order_info", "get_flight_info", "calculate_refund"},
    },
    "cancel_order": {
        "query_only":       {"get_order_info", "get_flight_info", "calculate_refund"},
        "need_confirmation": {"get_order_info", "get_flight_info", "calculate_refund"},
        "execute":          {"get_order_info", "get_flight_info", "calculate_refund", "cancel_order"},
    },
    "seat_query": {
        "query_only":       {"get_order_info", "get_flight_info", "get_seat_map"},
        "need_confirmation": {"get_order_info", "get_flight_info", "get_seat_map"},
        "execute":          {"get_order_info", "get_flight_info", "get_seat_map"},
    },
    "change_seat": {
        "query_only":       {"get_order_info", "get_flight_info", "get_seat_map"},
        "need_confirmation": {"get_order_info", "get_flight_info", "get_seat_map"},
        "execute":          {"get_order_info", "get_flight_info", "get_seat_map", "change_seat"},
    },
    "seat_change": {  # alias
        "query_only":       {"get_order_info", "get_flight_info", "get_seat_map"},
        "need_confirmation": {"get_order_info", "get_flight_info", "get_seat_map"},
        "execute":          {"get_order_info", "get_flight_info", "get_seat_map", "change_seat"},
    },
}


def select_tools_for_task(
    intent_level: str | None = None,
    task_type: str | None = None,
) -> list[str]:
    """返回本次任务允许的工具名列表。

    - 已知 task_type: 按 _TOOL_MAP 精确匹配
    - 未知 task_type + execute: 暴露所有工具（向后兼容 airline_small）
    - 未知 task_type + query_only/need_confirmation: 只暴露查询+计算工具，不暴露状态修改
    """
    intent = intent_level or "execute"
    tt = task_type or ""

    if tt and tt in _TOOL_MAP:
        intent_map = _TOOL_MAP[tt]
        tools = intent_map.get(intent, intent_map.get("execute", _COMMON_QUERY))
        return sorted(tools)

    # 未知 task_type — 向后兼容 airline_small
    tools: set[str] = set(_COMMON_QUERY)
    tools.update({"get_seat_map", "calculate_refund"})

    if intent == "execute":
        tools.update({"cancel_order", "change_seat"})
    # query_only / need_confirmation: calculate_refund 已在上方添加

    return sorted(tools)
