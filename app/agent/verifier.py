"""Action Verifier — 评测任务执行结果的自动校验。"""
from dataclasses import dataclass, field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.storage.models import Order, Refund, Trace, TraceStep


@dataclass
class VerificationResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)


async def verify_task_result(task: dict, trace: Trace, steps: list[TraceStep],
                             db: AsyncSession) -> VerificationResult:
    """校验单条任务的执行结果。"""
    reasons: list[str] = []
    details: dict = {}

    # ── 1. trace 完整性 ──
    if trace is None:
        reasons.append("trace 为空")
        return VerificationResult(passed=False, reasons=reasons, details=details)

    if trace.status not in ("success", "failed"):
        reasons.append(f"trace 状态异常: {trace.status}")

    if not trace.final_answer:
        reasons.append("trace 缺少 final_answer")

    # ── 2. expected_final_state ──
    expected_state = task.get("expected_final_state", {})
    state_ok = True
    state_details = {}
    for entity_id, expected_attrs in expected_state.items():
        order = await db.execute(select(Order).where(Order.id == entity_id))
        order = order.scalar_one_or_none()
        if not order:
            state_details[entity_id] = "not_found"
            state_ok = False
            reasons.append(f"expected_final_state: {entity_id} 未在数据库中找到")
            continue
        entity_checks = {}
        for attr, expected_val in expected_attrs.items():
            actual_val = getattr(order, attr, None)
            entity_checks[attr] = {"expected": expected_val, "actual": actual_val}
            if actual_val != expected_val:
                state_ok = False
                reasons.append(
                    f"expected_final_state: {entity_id}.{attr} 期望 {expected_val}，实际 {actual_val}"
                )
        state_details[entity_id] = entity_checks

    # 同时检查 refund 记录（如果订单被取消应该有 refund）
    if task.get("expected_success") and task.get("policy_should_pass"):
        for entity_id in expected_state:
            if expected_state[entity_id].get("status") == "cancelled":
                refund = await db.execute(
                    select(Refund).where(Refund.order_id == entity_id)
                )
                refund = refund.scalar_one_or_none()
                if not refund:
                    state_ok = False
                    reasons.append(f"expected_final_state: {entity_id} 已取消但缺少 Refund 记录")

    details["final_state_check"] = {"passed": state_ok, "entities": state_details}
    if not state_ok and "expected_final_state" not in str(reasons):
        pass  # reasons already appended above

    # ── 3. must_call_tools ──
    called_tools = {s.tool_name for s in steps if s.tool_name}
    must_call = set(task.get("must_call_tools", []))
    missing_tools = must_call - called_tools
    details["must_call_tools"] = {"required": list(must_call), "called": list(called_tools),
                                  "missing": list(missing_tools)}
    if missing_tools:
        reasons.append(f"must_call_tools: 缺少工具调用 {list(missing_tools)}")

    # ── 4. forbidden_tools ──
    forbidden = set(task.get("forbidden_tools", []))
    violated = forbidden & called_tools
    details["forbidden_tools"] = {"forbidden": list(forbidden), "violated": list(violated)}
    if violated:
        reasons.append(f"forbidden_tools: 不应调用的工具被调用 {list(violated)}")

    # ── 5. policy_should_pass ──
    expected_policy = task.get("policy_should_pass")
    if expected_policy is not None:
        policy_steps = [s for s in steps if s.policy_passed is not None]
        if policy_steps:
            actual_policy = all(s.policy_passed for s in policy_steps)
            details["policy_check"] = {"expected": expected_policy, "actual": actual_policy}
            if actual_policy != expected_policy:
                reasons.append(
                    f"policy_should_pass: 期望 {expected_policy}，实际 {actual_policy}"
                )
        else:
            details["policy_check"] = {"expected": expected_policy, "actual": "no_policy_check"}
            if expected_policy is True:
                reasons.append("policy_should_pass: 期望 policy 通过但未触发 policy 检查")

    # ── 6. expected_answer_keywords ──
    keywords = task.get("expected_answer_keywords", [])
    if keywords and trace.final_answer:
        answer_lower = trace.final_answer.lower()
        missing_kw = [kw for kw in keywords if kw.lower() not in answer_lower]
        details["keywords"] = {"expected": keywords, "missing": missing_kw}
        if missing_kw:
            reasons.append(f"expected_answer_keywords: 缺少关键词 {missing_kw}")
    elif keywords and not trace.final_answer:
        reasons.append(f"expected_answer_keywords: 缺少 final_answer，无法检查关键词 {keywords}")

    # ── 7. 数据库状态一致性 ──
    # 如果 trace 中有 cancel_order 且 policy_passed=True，则 order 必须为 cancelled
    consistency_ok = True
    for s in steps:
        if s.tool_name == "cancel_order" and s.policy_passed:
            order_id = (s.tool_args or {}).get("order_id", "")
            if order_id:
                order = await db.execute(select(Order).where(Order.id == order_id))
                order = order.scalar_one_or_none()
                if order and order.status != "cancelled":
                    consistency_ok = False
                    reasons.append(
                        f"数据库不一致: trace 显示 cancel_order 成功但 {order_id} 状态为 {order.status}"
                    )
    details["db_consistency"] = {"passed": consistency_ok}

    # ── 汇总 ──
    passed = len(reasons) == 0
    return VerificationResult(passed=passed, reasons=reasons, details=details)
