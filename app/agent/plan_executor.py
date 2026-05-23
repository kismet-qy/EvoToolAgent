"""Plan Executor — 确定性执行 LLM plan_scenario() 产出的 subgoals。

只执行只读工具。写工具（cancel_order, change_seat）一律跳过。
"""

from sqlalchemy.ext.asyncio import AsyncSession
from app.tools.base import TOOL_REGISTRY, ToolResult

# ── 写工具（禁止执行）──────────────────────────────────────────────────────────
_WRITE_TOOLS = {"cancel_order", "change_seat"}

# ── 子目标名 → 只读工具名映射 ──────────────────────────────────────────────────
_SUBGOAL_TOOL_MAP: dict[str, str | None] = {
    "resolve_order":          "get_order_info",
    "get_order_info":         "get_order_info",
    "get_flight_info":        "get_flight_info",
    "check_flight_status":    "get_flight_info",
    "calculate_refund":       "calculate_refund",
    "refund_fee_inquiry":     "calculate_refund",
    "refund_policy_inquiry":  None,  # policy retrieval, not a tool
    "get_seat_map":           "get_seat_map",
    "check_seat_availability": "get_seat_map",
    "recommend_seat":         "get_seat_map",
    "retrieve_policy":        None,  # policy retrieval, not a tool
    "seat_fee_inquiry":       None,  # policy retrieval
    "seat_policy_inquiry":    None,  # policy retrieval
    "classify_current_seat":  "get_order_info",
    "find_available_preferred_seats": "get_seat_map",
    "explain_refund_implications": None,  # answer generation, not a tool
    "acknowledge_rejection":  None,  # no tool needed
    "ask_confirmation_before_change": None,  # flow control
    "ask_confirmation_before_cancel": None,
}


def normalize_subgoal_name(name: str) -> str:
    """归并 LLM 产出的子目标名为标准名。"""
    name = name.strip().lower().replace(" ", "_").replace("-", "_")
    # Direct match
    if name in _SUBGOAL_TOOL_MAP:
        return name
    # Fuzzy mapping
    _ALIASES: dict[str, str] = {
        "resolve": "resolve_order",
        "find_order": "resolve_order",
        "lookup_order": "resolve_order",
        "order_lookup": "resolve_order",
        "get_order": "get_order_info",
        "order_info": "get_order_info",
        "flight_info": "get_flight_info",
        "flight_status": "check_flight_status",
        "check_flight": "check_flight_status",
        "refund": "calculate_refund",
        "calc_refund": "calculate_refund",
        "refund_calc": "calculate_refund",
        "refund_amount": "calculate_refund",
        "fee": "calculate_refund",
        "seat_map": "get_seat_map",
        "seats": "get_seat_map",
        "available_seats": "check_seat_availability",
        "check_seats": "check_seat_availability",
        "recommend": "recommend_seat",
        "seat_recommend": "recommend_seat",
        "policy": "retrieve_policy",
        "get_policy": "retrieve_policy",
        "retrieve": "retrieve_policy",
        "seat_preference": "find_available_preferred_seats",
        "preferred_seats": "find_available_preferred_seats",
        "classify_seat": "classify_current_seat",
        "current_seat": "classify_current_seat",
    }
    return _ALIASES.get(name, name)


def _tool_args_for_subgoal(subgoal: str, order_id: str | None, flight_id: str | None) -> dict:
    """根据子目标名构建工具参数。"""
    tool_name = _SUBGOAL_TOOL_MAP.get(subgoal)
    if tool_name is None:
        return {}
    if tool_name in ("get_order_info", "calculate_refund", "get_seat_map"):
        return {"order_id": order_id} if order_id else {}
    if tool_name == "get_flight_info":
        return {"flight_id": flight_id} if flight_id else {}
    return {}


async def execute_plan_subgoals(
    db: AsyncSession,
    subgoals: list[str],
    order_id: str | None,
    flight_id: str | None = None,
    required_policies: list[str] | None = None,
    skip_subgoals: set[str] | None = None,
) -> dict:
    """按 subgoals 列表顺序执行只读工具。

    只执行 _SUBGOAL_TOOL_MAP 中映射到具体工具的子目标。
    写工具（cancel_order, change_seat）始终跳过。

    返回:
    {
      "used_plan_executor": true,
      "subgoal_observations": [...],
      "skipped_subgoals": [...],
      "missing_fields": [...],
      "required_policies": [...],
      "errors": []
    }
    """
    skip = skip_subgoals or set()
    observations: list[dict] = []
    skipped: list[dict] = []
    errors: list[dict] = []
    policies_required: list[str] = list(required_policies or [])
    executed_tools: set[str] = set()

    for raw_subgoal in subgoals:
        name = normalize_subgoal_name(raw_subgoal)

        if name in skip:
            skipped.append({"subgoal": raw_subgoal, "canonical": name,
                           "reason": "already_executed_in_dispatch"})
            continue

        tool_name = _SUBGOAL_TOOL_MAP.get(name)

        # 无工具映射的子目标 → policy retrieval 或 flow control
        if tool_name is None:
            if "policy" in name or "fee_inquiry" in name:
                skipped.append({"subgoal": raw_subgoal, "canonical": name,
                               "reason": "policy_retrieval_handled_separately"})
                if "refund" in name or "refund" in raw_subgoal:
                    policies_required.append("refund_policy")
                elif "seat" in name or "fee" in name:
                    policies_required.append("seat_policy")
                else:
                    policies_required.append("general_policy")
                continue
            if name in ("explain_refund_implications", "acknowledge_rejection",
                        "ask_confirmation_before_change", "ask_confirmation_before_cancel"):
                skipped.append({"subgoal": raw_subgoal, "canonical": name,
                               "reason": "flow_control_handled_by_answer_generator"})
                continue
            skipped.append({"subgoal": raw_subgoal, "canonical": name,
                           "reason": "no_tool_mapping"})
            continue

        # 写工具拦截
        if tool_name in _WRITE_TOOLS:
            skipped.append({"subgoal": raw_subgoal, "canonical": name,
                           "reason": "write_action_requires_pending_confirmation",
                           "tool": tool_name})
            continue

        # 去重：同一工具只执行一次
        if tool_name in executed_tools:
            skipped.append({"subgoal": raw_subgoal, "canonical": name,
                           "reason": f"tool_{tool_name}_already_executed"})
            continue

        # 执行工具
        tool = TOOL_REGISTRY.get(tool_name)
        if not tool:
            errors.append({"subgoal": raw_subgoal, "canonical": name,
                          "reason": f"tool_{tool_name}_not_found"})
            continue

        args = _tool_args_for_subgoal(name, order_id, flight_id)
        if not args:
            skipped.append({"subgoal": raw_subgoal, "canonical": name,
                           "reason": "missing_required_args",
                           "tool": tool_name})
            continue

        try:
            r: ToolResult = await tool.execute(db, **args)
            executed_tools.add(tool_name)
            observations.append({
                "subgoal": raw_subgoal,
                "canonical": name,
                "tool": tool_name,
                "status": r.status,
                "result": _tool_summary(r),
            })
        except Exception as e:
            errors.append({"subgoal": raw_subgoal, "canonical": name,
                          "tool": tool_name, "reason": str(e)})

    # 补入 required_policies（去重）
    seen = set()
    unique_policies = []
    for p in policies_required:
        if p not in seen:
            seen.add(p)
            unique_policies.append(p)

    return {
        "used_plan_executor": True,
        "subgoal_observations": observations,
        "skipped_subgoals": skipped,
        "missing_fields": [],
        "required_policies": unique_policies,
        "errors": errors,
    }


def merge_plan_results_into_tool_results(
    plan_result: dict,
    existing_tool_results: dict[str, dict],
) -> dict[str, dict]:
    """将 plan_executor 产出合并到 tool_results 中供 _generate_answer 使用。"""
    merged = dict(existing_tool_results)
    for obs in plan_result.get("subgoal_observations", []):
        tool_name = obs.get("tool", "")
        result = obs.get("result", {})
        if tool_name and tool_name not in merged:
            merged[tool_name] = result
        elif tool_name:
            # 同名工具保留先执行的结果
            pass
    return merged


def _tool_summary(r: ToolResult) -> dict:
    return {"status": r.status, "data": r.data, "message": r.message}
