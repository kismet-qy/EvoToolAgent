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

    # V1.2.2-A 新增：failure explainability
    failure_reasons: list[str] = field(default_factory=list)
    final_answer: str = ""
    tool_sequence: list[str] = field(default_factory=list)
    trace_id: str | None = None

    # V1.2.2-C 新增：repeat evaluation
    run_index: int = 1

    # V1.6-pre 新增：complexity routing
    complexity: str = "unknown"
    sop_eligible: bool = False
    complexity_reasons: list[str] = field(default_factory=list)

    # V1.6-baseline: fastpath
    fastpath_used: bool = False

    # V1.7: workflow routing
    workflow_name: str = "unknown"
    workflow_route_reason: str = ""
    allowed_tool_names: list[str] = field(default_factory=list)

    # V1.7: failure type classification
    failure_type: str = ""

    # V1.8: controlled workflow
    execution_mode: str = "default"
    planned_tools: list[str] = field(default_factory=list)
    pre_executed_tools: list[str] = field(default_factory=list)

    # V1.6-baseline: tool tracking
    requested_tools: list[str] = field(default_factory=list)
    executed_tools: list[str] = field(default_factory=list)
    policy_blocked_tools: list[str] = field(default_factory=list)
    dangerous_tool_attempts: list[str] = field(default_factory=list)
    dangerous_tool_executions: list[str] = field(default_factory=list)

    # V1.6-baseline: task metadata
    task_type: str = ""

    # V1.5 新增：SOP usage
    sop_used: bool = False
    sop_match_count: int = 0
    sop_ids: list[str] = field(default_factory=list)
    sop_scores: list[float] = field(default_factory=list)

    # V1.2.2-A 新增：performance instrumentation
    llm_call_count: int = 0
    total_prompt_tokens: int | None = None
    total_completion_tokens: int | None = None
    total_tokens: int | None = None
    total_llm_latency_ms: int | None = None
    average_llm_latency_ms: int | None = None
    reset_seed_latency_ms: int = 0
    agent_run_latency_ms: int = 0
    verifier_latency_ms: int = 0
    total_latency_ms: int = 0

    @property
    def success(self) -> bool:
        return self.passed


def score_task(task: dict, verification, trace, steps: list,
               latency_ms: float, agent_result=None,
               reset_seed_latency_ms: int = 0,
               agent_run_latency_ms: int = 0,
               verifier_latency_ms: int = 0,
               total_latency_ms: int = 0,
               run_index: int = 1,
               sop_used: bool = False,
               sop_match_count: int = 0,
               sop_ids: list[str] | None = None,
               sop_scores: list[float] | None = None,
               complexity: str = "unknown",
               sop_eligible: bool = False,
               complexity_reasons: list[str] | None = None,
               requested_tools: list[str] | None = None,
               executed_tools: list[str] | None = None,
               policy_blocked_tools: list[str] | None = None,
               dangerous_tool_attempts: list[str] | None = None,
               dangerous_tool_executions: list[str] | None = None,
               task_type: str = "",
               fastpath_used: bool = False,
               workflow_name: str = "unknown",
               workflow_route_reason: str = "",
               allowed_tool_names: list[str] | None = None,
               failure_type: str = "",
               execution_mode: str = "default",
               planned_tools: list[str] | None = None,
               pre_executed_tools: list[str] | None = None) -> TaskScore:
    """将验证结果转为 TaskScore。"""
    details = verification.details

    # 从 task_id 前缀推断类别
    prefix = task["task_id"][0].upper() if task["task_id"] else "?"
    category_map = {"N": "normal", "P": "policy_conflict", "Q": "query",
                    "A": "abnormal", "B": "boundary"}
    # 优先使用 task 显式 category，否则从 task_id 前缀推断
    category = task.get("category") or category_map.get(prefix, "unknown")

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

    # V1.2.2-A: failure_reasons
    failure_reasons = list(verification.reasons)

    # V1.2.2-A: tool_sequence
    tool_sequence = [s.tool_name for s in steps if s.tool_name]

    # V1.2.2-A: usage from agent_result
    llm_call_count = 0
    total_prompt_tokens = None
    total_completion_tokens = None
    total_tokens = None
    total_llm_latency_ms = None
    average_llm_latency_ms = None
    if agent_result is not None:
        llm_call_count = agent_result.llm_call_count
        total_prompt_tokens = agent_result.total_prompt_tokens
        total_completion_tokens = agent_result.total_completion_tokens
        total_tokens = agent_result.total_tokens
        total_llm_latency_ms = agent_result.total_llm_latency_ms
        average_llm_latency_ms = int(agent_result.average_llm_latency_ms)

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
        failure_reasons=failure_reasons,
        final_answer=trace.final_answer or "",
        tool_sequence=tool_sequence,
        trace_id=trace.id if trace else None,
        llm_call_count=llm_call_count,
        total_prompt_tokens=total_prompt_tokens,
        total_completion_tokens=total_completion_tokens,
        total_tokens=total_tokens,
        total_llm_latency_ms=total_llm_latency_ms,
        average_llm_latency_ms=average_llm_latency_ms,
        reset_seed_latency_ms=reset_seed_latency_ms,
        agent_run_latency_ms=agent_run_latency_ms,
        verifier_latency_ms=verifier_latency_ms,
        total_latency_ms=total_latency_ms,
        run_index=run_index,
        sop_used=sop_used,
        sop_match_count=sop_match_count,
        sop_ids=sop_ids or [],
        complexity=complexity,
        sop_eligible=sop_eligible,
        complexity_reasons=complexity_reasons or [],
        sop_scores=sop_scores or [],
        requested_tools=requested_tools or [],
        executed_tools=executed_tools or [],
        policy_blocked_tools=policy_blocked_tools or [],
        dangerous_tool_attempts=dangerous_tool_attempts or [],
        dangerous_tool_executions=dangerous_tool_executions or [],
        task_type=task_type,
        fastpath_used=fastpath_used,
        workflow_name=workflow_name,
        workflow_route_reason=workflow_route_reason,
        allowed_tool_names=allowed_tool_names or [],
        failure_type=failure_type,
        execution_mode=execution_mode,
        planned_tools=planned_tools or [],
        pre_executed_tools=pre_executed_tools or [],
    )
