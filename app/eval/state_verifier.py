"""State Verifier — V1.0 数据库最终状态断言框架。

基础结构，当前不强制接入所有 case。
提供面向 eval task 的 expected_final_state 校验能力。
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.storage.models import Order


async def verify_final_state(
    db: AsyncSession,
    expected_final_state: dict | None,
) -> tuple[bool, list[str]]:
    """校验数据库最终状态是否符合预期。

    Args:
        db: 数据库 session。
        expected_final_state: 形如 {"order_001": {"current_seat": "14A", "status": "active"}} 的 dict。

    Returns:
        (passed, failures): 是否全部通过，以及失败信息列表。
    """
    if not expected_final_state:
        return True, []

    failures: list[str] = []

    for order_id, expected_fields in expected_final_state.items():
        result = await db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()

        if not order:
            failures.append(f"订单 {order_id} 不存在")
            continue

        for field, expected_value in (expected_fields or {}).items():
            actual_value = getattr(order, field, None)
            if actual_value != expected_value:
                failures.append(
                    f"{order_id}.{field} 预期 {expected_value}，实际 {actual_value}"
                )

    return len(failures) == 0, failures


def build_expected_state_from_task(task: dict) -> dict | None:
    """从评测 task 定义中提取 expected_final_state。

    用于 eval runner 在任务执行后调用 verify_final_state。
    """
    return task.get("expected_final_state")
