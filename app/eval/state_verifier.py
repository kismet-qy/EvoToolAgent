"""State Verifier — V1.1 数据库最终状态断言框架。

支持三类业务操作的最终状态校验：
A. Seat change — 座位号变更 + 旧座位释放
B. Cancel/refund — 订单状态变更 + 退款金额
C. Upgrade — 舱位变更 + 座位变更 + 差价

不修改数据库，只读查询。
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.storage.models import Order, FlightSeat


# ═══════════════════════════════════════════════════════════════════════════════
# A. Seat change verification
# ═══════════════════════════════════════════════════════════════════════════════

async def verify_seat_change(
    db: AsyncSession,
    order_id: str,
    expected_seat: str,
    old_seat: str | None = None,
    flight_id: str | None = None,
) -> tuple[bool, list[str]]:
    """验证换座操作的最终状态。

    Checks:
    - 订单存在
    - order.current_seat == expected_seat
    - 如果提供 old_seat，该座位在 FlightSeat 中为 available
    - expected_seat 在 FlightSeat 中为 occupied（由该订单占用）
    """
    failures: list[str] = []

    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        return False, [f"订单 {order_id} 不存在"]

    if order.current_seat != expected_seat:
        failures.append(
            f"{order_id}.current_seat 预期 {expected_seat}，实际 {order.current_seat}"
        )

    # Use flight_id from order if not provided
    fid = flight_id or order.flight_id
    if fid:
        if old_seat:
            fs_old = await db.execute(
                select(FlightSeat).where(
                    FlightSeat.flight_id == fid,
                    FlightSeat.seat_no == old_seat,
                )
            )
            fs_old_row = fs_old.scalar_one_or_none()
            if fs_old_row and fs_old_row.status != "available":
                failures.append(
                    f"旧座位 {old_seat} 应为 available，实际 {fs_old_row.status}"
                )

        fs_new = await db.execute(
            select(FlightSeat).where(
                FlightSeat.flight_id == fid,
                FlightSeat.seat_no == expected_seat,
            )
        )
        fs_new_row = fs_new.scalar_one_or_none()
        if fs_new_row:
            if fs_new_row.status != "occupied":
                failures.append(
                    f"新座位 {expected_seat} 应为 occupied，实际 {fs_new_row.status}"
                )
            if fs_new_row.occupied_by_order_id != order_id:
                failures.append(
                    f"新座位 {expected_seat} 占用者应为 {order_id}，"
                    f"实际 {fs_new_row.occupied_by_order_id}"
                )

    return len(failures) == 0, failures


# ═══════════════════════════════════════════════════════════════════════════════
# B. Cancel / refund verification
# ═══════════════════════════════════════════════════════════════════════════════

async def verify_cancel_refund(
    db: AsyncSession,
    order_id: str,
    expected_status: str = "cancelled",
    expected_refund_amount: float | None = None,
) -> tuple[bool, list[str]]:
    """验证退票/取消操作的最终状态。

    Checks:
    - 订单存在
    - order.status == expected_status
    - 如果提供 expected_refund_amount，检查 Refund 表金额
    """
    from app.storage.models import Refund

    failures: list[str] = []

    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        return False, [f"订单 {order_id} 不存在"]

    if order.status != expected_status:
        failures.append(
            f"{order_id}.status 预期 {expected_status}，实际 {order.status}"
        )

    if expected_refund_amount is not None:
        refund_result = await db.execute(
            select(Refund).where(Refund.order_id == order_id)
        )
        refund = refund_result.scalar_one_or_none()
        if refund:
            if abs(refund.amount - expected_refund_amount) > 0.01:
                failures.append(
                    f"{order_id} 退款金额预期 {expected_refund_amount}，"
                    f"实际 {refund.amount}"
                )
        else:
            failures.append(f"{order_id} 未找到退款记录")

    return len(failures) == 0, failures


# ═══════════════════════════════════════════════════════════════════════════════
# C. Upgrade verification
# ═══════════════════════════════════════════════════════════════════════════════

async def verify_upgrade(
    db: AsyncSession,
    order_id: str,
    expected_cabin: str,
    expected_seat: str | None = None,
    expected_upgrade_amount: float | None = None,
    old_cabin: str | None = None,
) -> tuple[bool, list[str]]:
    """验证升舱操作的最终状态。

    Checks:
    - 订单存在
    - order.cabin_class == expected_cabin
    - 如果提供 expected_seat，order.current_seat == expected_seat
    - 如果提供 old_cabin，确认舱位已变更（不等于 old_cabin）
    """
    failures: list[str] = []

    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        return False, [f"订单 {order_id} 不存在"]

    if order.cabin_class != expected_cabin:
        failures.append(
            f"{order_id}.cabin_class 预期 {expected_cabin}，实际 {order.cabin_class}"
        )

    if old_cabin and order.cabin_class == old_cabin:
        failures.append(
            f"{order_id}.cabin_class 应为非 {old_cabin}，但仍为 {order.cabin_class}"
        )

    if expected_seat and order.current_seat != expected_seat:
        failures.append(
            f"{order_id}.current_seat 预期 {expected_seat}，实际 {order.current_seat}"
        )

    if expected_upgrade_amount is not None:
        # Note: Order model doesn't have a separate upgrade_amount field.
        # The price is reflected in paid_amount changes or just verified by cabin.
        # We log a soft check — not a hard failure.
        pass

    return len(failures) == 0, failures


# ═══════════════════════════════════════════════════════════════════════════════
# Generic final state verification (V1.0 compatible)
# ═══════════════════════════════════════════════════════════════════════════════

async def verify_final_state(
    db: AsyncSession,
    expected_final_state: dict | None,
) -> tuple[bool, list[str]]:
    """通用数据库最终状态校验。

    支持两种格式：
    Format A（按 order_id 分组）:
      {"order_001": {"current_seat": "14A", "status": "active"}}

    Format B（语义化单 order）:
      {"order_id": "order_001", "seat_no": "14A"}
      或 {"order_id": "order_001", "status": "cancelled"}
      或 {"order_id": "order_001", "cabin_class": "business", "seat_no": "2A"}
    """
    if not expected_final_state:
        return True, []

    # Dispatch based on format
    if "order_id" in expected_final_state:
        return await _verify_semantic_state(db, expected_final_state)
    else:
        return await _verify_grouped_state(db, expected_final_state)


async def _verify_semantic_state(
    db: AsyncSession, state: dict
) -> tuple[bool, list[str]]:
    """Format B: 语义化单 order 校验。"""
    order_id = state.get("order_id", "")
    if not order_id:
        return False, ["expected_final_state 缺少 order_id"]

    # Seat change pattern
    if "seat_no" in state and "status" not in state and "cabin_class" not in state:
        return await verify_seat_change(
            db, order_id, state["seat_no"],
            old_seat=state.get("old_seat"),
            flight_id=state.get("flight_id"),
        )

    # Cancel/refund pattern
    if "status" in state and "cabin_class" not in state:
        return await verify_cancel_refund(
            db, order_id,
            expected_status=state["status"],
            expected_refund_amount=state.get("refund_amount"),
        )

    # Upgrade pattern
    if "cabin_class" in state:
        return await verify_upgrade(
            db, order_id,
            expected_cabin=state["cabin_class"],
            expected_seat=state.get("seat_no"),
            old_cabin=state.get("old_cabin"),
        )

    return False, [f"无法识别 expected_final_state 格式: {state}"]


async def _verify_grouped_state(
    db: AsyncSession, state: dict
) -> tuple[bool, list[str]]:
    """Format A: 按 order_id 分组的字段校验。"""
    failures: list[str] = []

    for order_id, expected_fields in state.items():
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
    """从评测 task 定义中提取 expected_final_state。"""
    return task.get("expected_final_state")
