"""工具执行器 — 调度工具执行并集成 Policy Checker。"""
from sqlalchemy.ext.asyncio import AsyncSession
from app.tools.base import TOOL_REGISTRY, ToolResult
# 触发工具注册
from app.tools import user_tool, flight_tool, order_tool, refund_tool  # noqa: F401
from app.agent.policy_checker import check_cancel_order


class ExecutionResult:
    def __init__(self, tool_result: ToolResult, policy_passed=None, policy_reason=None):
        self.tool_result = tool_result
        self.policy_passed = policy_passed
        self.policy_reason = policy_reason


async def execute_tool(db: AsyncSession, tool_name: str, tool_args: dict) -> ExecutionResult:
    tool = TOOL_REGISTRY.get(tool_name)
    if not tool:
        return ExecutionResult(ToolResult(status="error", message=f"未知工具: {tool_name}"))

    # cancel_order 需要先经过 Policy Checker
    if tool_name == "cancel_order":
        order_id = tool_args.get("order_id", "")
        confirm = tool_args.get("confirm", False)
        policy = await check_cancel_order(db, order_id, confirm)
        if not policy.passed:
            return ExecutionResult(
                ToolResult(status="error", message=f"Policy 检查失败: {policy.reason}"),
                policy_passed=False,
                policy_reason=policy.reason,
            )

    tool_result = await tool.execute(db, **tool_args)

    if tool_name == "cancel_order":
        return ExecutionResult(tool_result, policy_passed=True, policy_reason="所有 policy 检查通过")

    return ExecutionResult(tool_result)
