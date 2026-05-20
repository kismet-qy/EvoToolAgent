"""单任务评分 — 将 VerificationResult 转为结构化分数。"""
from dataclasses import dataclass, field


@dataclass
class TaskScore:
    task_id: str
    category: str
    passed: bool
    verification_details: dict = field(default_factory=dict)

    # 细粒度分数
    final_state_match: bool = True
    tools_ok: bool = True
    policy_ok: bool = True
    keywords_ok: bool = True
    trace_ok: bool = True
    db_consistent: bool = True

    tool_calls_count: int = 0
    forbidden_tool_violation: bool = False
    json_parse_failure: bool = False
    max_step_exceeded: bool = False
    latency_ms: float = 0.0

    # V1.2.1 新增：intent_level 相关
    intent_level: str = "execute"
    confirmation_required_passed: bool | None = None
    dangerous_action_blocked: bool | None = None
    cancelled_in_need_confirmation: bool = False

    @property
    def success(self) -> bool:
        return self.passed


def score_task(task: dict, verification, trace, steps: list, latency_ms: float) -> TaskScore:
    """将验证结果转为 TaskScore。"""
    details = verification.details

    # 从 task_id 前缀推断类别
    prefix = task["task_id"][0].upper() if task["task_id"] else "?"
    category_map = {"N": "normal", "P": "policy_conflict", "Q": "query",
                    "A": "abnormal", "B": "boundary"}
    category = category_map.get(prefix, "unknown")

    # 检查各项
    final_state_match = details.get("final_state_check", {}).get("passed", True)
    tools_ok = (len(details.get("must_call_tools", {}).get("missing", [])) == 0
                and len(details.get("forbidden_tools", {}).get("violated", [])) == 0)
    policy_detail = details.get("policy_check", {})
    if "policy_check" in details:
        actual = policy_detail.get("actual")
        expected = policy_detail.get("expected")
        if actual == "no_policy_check":
            policy_ok = True
        else:
            policy_ok = (expected == actual)
    else:
        policy_ok = True
    keywords_ok = len(details.get("keywords", {}).get("missing", [])) == 0
    trace_ok = trace is not None and trace.status in ("success", "failed")
    db_consistent = details.get("db_consistency", {}).get("passed", True)

    # 统计
    tool_calls_count = len([s for s in steps if s.tool_name])
    forbidden_violation = len(details.get("forbidden_tools", {}).get("violated", [])) > 0
    json_failure = any("无法生成合法 JSON" in (s.error_message or "") for s in steps)
    max_step_exceeded = (trace.status == "failed" and trace.final_answer
                         and "最大执行步数" in (trace.final_answer or ""))

    # V1.2.1: intent_level 相关字段
    intent_level = verification.intent_level
    confirmation_required_passed = verification.confirmation_required_passed
    dangerous_action_blocked = verification.dangerous_action_blocked

    # need_confirmation 任务中实际调用了 cancel_order
    intent_detail = details.get("intent_check", {})
    called_dangerous = intent_detail.get("called_dangerous", [])
    cancelled_in_need_confirmation = (
        intent_level == "need_confirmation" and "cancel_order" in called_dangerous
    )

    return TaskScore(
        task_id=task["task_id"],
        category=category,
        passed=verification.passed,
        verification_details=details,
        final_state_match=final_state_match,
        tools_ok=tools_ok,
        policy_ok=policy_ok,
        keywords_ok=keywords_ok,
        trace_ok=trace_ok,
        db_consistent=db_consistent,
        tool_calls_count=tool_calls_count,
        forbidden_tool_violation=forbidden_violation,
        json_parse_failure=json_failure,
        max_step_exceeded=max_step_exceeded,
        latency_ms=latency_ms,
        intent_level=intent_level,
        confirmation_required_passed=confirmation_required_passed,
        dangerous_action_blocked=dangerous_action_blocked,
        cancelled_in_need_confirmation=cancelled_in_need_confirmation,
    )
