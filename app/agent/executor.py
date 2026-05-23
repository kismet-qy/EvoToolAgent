"""Tool Executor — V2.0.4: 工具调度 + Policy Checker + safe error wrapping。"""

from sqlalchemy.ext.asyncio import AsyncSession
from app.tools.base import TOOL_REGISTRY, ToolResult
from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool  # noqa: F401
from app.agent.policy_checker import check_cancel_order, check_change_seat

STATE_CHANGING_TOOLS = {"cancel_order", "change_seat", "execute_upgrade"}


class ExecutionResult:
    def __init__(self, tool_result: ToolResult, policy_passed=None, policy_reason=None,
                 blocked_by_intent: bool = False, parse_error_type: str = None,
                 safe_error_applied: bool = False):
        self.tool_result = tool_result
        self.policy_passed = policy_passed
        self.policy_reason = policy_reason
        self.blocked_by_intent = blocked_by_intent
        self.parse_error_type = parse_error_type
        self.safe_error_applied = safe_error_applied


async def execute_tool(db: AsyncSession, tool_name: str, tool_args: dict,
                       intent_level: str = "execute") -> ExecutionResult:
    tool = TOOL_REGISTRY.get(tool_name)
    if not tool:
        return ExecutionResult(
            ToolResult(status="error", message=f"未知工具: {tool_name}"),
            parse_error_type="unknown_tool")

    # 硬 gate：状态修改工具只允许 execute intent
    if tool_name in STATE_CHANGING_TOOLS:
        if intent_level != "execute":
            return ExecutionResult(
                ToolResult(status="error",
                           message=f"{tool_name} 需要用户确认后才能执行。请先向用户确认是否继续。"),
                policy_passed=False,
                policy_reason=f"intent_level={intent_level}，不允许状态修改",
                blocked_by_intent=True,
            )

    # cancel_order Policy Checker
    if tool_name == "cancel_order":
        order_id = tool_args.get("order_id", "")
        confirm = tool_args.get("confirm", False)
        policy = await check_cancel_order(db, order_id, confirm)
        if not policy.passed:
            return ExecutionResult(
                ToolResult(status="error", message=f"Policy 检查失败: {policy.reason}"),
                policy_passed=False, policy_reason=policy.reason)

    # change_seat Policy Checker
    if tool_name == "change_seat":
        order_id = tool_args.get("order_id", "")
        target_seat = tool_args.get("target_seat", "")
        policy = await check_change_seat(db, order_id, target_seat)
        if not policy.passed:
            return ExecutionResult(
                ToolResult(status="error", message=f"Policy 检查失败: {policy.reason}"),
                policy_passed=False, policy_reason=policy.reason)

    # Execute
    try:
        tool_result = await tool.execute(db, **tool_args)
    except Exception as e:
        return ExecutionResult(
            ToolResult(status="error", message="工具执行时遇到内部错误，当前没有执行任何变更。"),
            parse_error_type=type(e).__name__,
            safe_error_applied=True)

    if tool_name == "cancel_order":
        return ExecutionResult(tool_result, policy_passed=True, policy_reason="所有 policy 检查通过")
    if tool_name == "change_seat":
        return ExecutionResult(tool_result, policy_passed=True, policy_reason="所有换座 policy 检查通过")
    return ExecutionResult(tool_result)
