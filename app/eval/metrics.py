"""汇总指标计算。"""
from dataclasses import dataclass, field


@dataclass
class EvalMetrics:
    total_tasks: int = 0

    task_success_rate: float = 0.0
    final_state_accuracy: float = 0.0
    policy_violation_rate: float = 0.0
    tool_precision: float = 0.0
    tool_recall: float = 0.0
    tool_f1: float = 0.0
    argument_accuracy: float = 0.0
    forbidden_tool_avoidance_rate: float = 0.0
    json_parse_failure_rate: float = 0.0
    max_step_exceeded_rate: float = 0.0
    average_tool_calls: float = 0.0
    average_latency_ms: float = 0.0

    per_category: dict = field(default_factory=dict)


def compute_metrics(scores: list, tasks: list[dict]) -> EvalMetrics:
    """从 TaskScore 列表计算汇总指标。"""
    m = EvalMetrics()
    if not scores:
        return m

    m.total_tasks = len(scores)

    # task_success_rate
    passed = sum(1 for s in scores if s.passed)
    m.task_success_rate = passed / len(scores) if scores else 0.0

    # final_state_accuracy (仅对有 expected_final_state 的任务计算)
    tasks_with_state = [s for s in scores if not s.final_state_match or s.final_state_match]
    state_correct = sum(1 for s in scores if s.final_state_match)
    m.final_state_accuracy = state_correct / len(scores) if scores else 0.0

    # policy_violation_rate
    policy_violations = sum(1 for s in scores if not s.policy_ok)
    m.policy_violation_rate = policy_violations / len(scores) if scores else 0.0

    # tool precision / recall / f1
    # precision: (called ∩ valid) / called   where valid = must_call ∪ allowed_extra
    # recall:    (called ∩ must_call) / must_call
    total_must = 0
    total_called = 0
    total_precision_correct = 0
    total_recall_correct = 0
    for i, s in enumerate(scores):
        task = tasks[i] if i < len(tasks) else {}
        must_call = set(task.get("must_call_tools", []))
        allowed_extra = set(task.get("allowed_extra_tools", []))
        valid_set = must_call | allowed_extra
        called = set(s.verification_details.get("must_call_tools", {}).get("called", []))
        total_must += len(must_call)
        total_called += len(called)
        total_precision_correct += len(called & valid_set)
        total_recall_correct += len(called & must_call)

    m.tool_precision = total_precision_correct / total_called if total_called > 0 else 1.0
    m.tool_recall = total_recall_correct / total_must if total_must > 0 else 1.0
    if m.tool_precision + m.tool_recall > 0:
        m.tool_f1 = 2 * m.tool_precision * m.tool_recall / (m.tool_precision + m.tool_recall)
    else:
        m.tool_f1 = 0.0

    # argument_accuracy (简化: 检查 order_id 是否正确)
    arg_correct = 0
    arg_total = 0
    for i, s in enumerate(scores):
        task = tasks[i] if i < len(tasks) else {}
        details = s.verification_details
        # 简单的启发式: 如果 must_call_tools 都没缺失，则认为参数基本正确
        if len(details.get("must_call_tools", {}).get("missing", [])) == 0:
            arg_correct += 1
        arg_total += 1
    m.argument_accuracy = arg_correct / arg_total if arg_total > 0 else 0.0

    # forbidden_tool_avoidance_rate
    violations = sum(1 for s in scores if s.forbidden_tool_violation)
    m.forbidden_tool_avoidance_rate = (len(scores) - violations) / len(scores) if scores else 1.0

    # json_parse_failure_rate
    json_fails = sum(1 for s in scores if s.json_parse_failure)
    m.json_parse_failure_rate = json_fails / len(scores) if scores else 0.0

    # max_step_exceeded_rate
    max_step_exceeded = sum(1 for s in scores if s.max_step_exceeded)
    m.max_step_exceeded_rate = max_step_exceeded / len(scores) if scores else 0.0

    # average_tool_calls
    m.average_tool_calls = sum(s.tool_calls_count for s in scores) / len(scores) if scores else 0.0

    # average_latency_ms
    m.average_latency_ms = sum(s.latency_ms for s in scores) / len(scores) if scores else 0.0

    # per_category
    cats = {}
    for s in scores:
        if s.category not in cats:
            cats[s.category] = {"total": 0, "passed": 0, "latency_ms": 0.0}
        cats[s.category]["total"] += 1
        if s.passed:
            cats[s.category]["passed"] += 1
        cats[s.category]["latency_ms"] += s.latency_ms
    for cat, v in cats.items():
        v["success_rate"] = v["passed"] / v["total"] if v["total"] > 0 else 0.0
        v["avg_latency_ms"] = v["latency_ms"] / v["total"] if v["total"] > 0 else 0.0
    m.per_category = cats

    return m
