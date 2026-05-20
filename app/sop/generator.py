"""SOP Candidate Generator — 从成功评测轨迹中沉淀 SOP。"""
import hashlib
from app.sop.schema import SOPCandidate


def _sop_id(domain: str, task_type: str, intent_level: str, category: str, tool_sequence: list[str]) -> str:
    """生成稳定可读的 sop_id。"""
    seq_str = ",".join(tool_sequence)
    key = f"{domain}|{task_type}|{intent_level}|{category}|{seq_str}"
    h = hashlib.sha1(key.encode()).hexdigest()[:8]
    return f"sop_{domain}_{task_type}_{intent_level}_{h}"


def _infer_task_type(tool_sequence: list[str]) -> str:
    """从 tool_sequence 推断 task_type。"""
    seq = tool_sequence or []
    if "cancel_order" in seq:
        return "cancel_order"
    if "calculate_refund" in seq:
        return "refund_inquiry"
    if seq == ["get_order_info"]:
        return "order_lookup"
    if "get_flight_info" in seq:
        return "flight_lookup"
    return "general_tool_task"


def _infer_response_obligations(intent_level: str, category: str) -> list[str]:
    """从 intent_level 和 category 推断回复义务。"""
    obligations: list[str] = []
    if intent_level == "need_confirmation":
        obligations.append("ask_user_confirmation_before_state_change")
    if category == "policy_conflict":
        obligations.append("explain_policy_reason")
    if category == "abnormal":
        obligations.append("explain_abnormal_state")
    if category == "query":
        obligations.append("answer_query_without_state_change")
    return obligations


def _infer_preconditions(intent_level: str, category: str) -> list[str]:
    """从 intent_level 和 category 生成前置条件。"""
    pre: list[str] = []
    if intent_level:
        pre.append(f"intent_level == {intent_level}")
    if category:
        pre.append(f"category == {category}")
    return pre


def _infer_postconditions(
    tool_sequence: list[str], intent_level: str, must_call_tools: list[str],
    forbidden_tools: list[str],
) -> list[str]:
    """从 tool_sequence、intent_level、工具约束生成后置条件。"""
    post: list[str] = []
    seq = tool_sequence or []
    if "cancel_order" in seq:
        post.append("order_status_should_be_cancelled_when_policy_allows")
    if intent_level == "query_only":
        post.append("database_state_should_not_change")
    if intent_level == "need_confirmation":
        post.append("state_changing_tools_should_not_be_called")
    if must_call_tools:
        post.append(f"must_call_tools: {', '.join(sorted(must_call_tools))}")
    if forbidden_tools:
        post.append(f"forbidden_tools_must_be_avoided: {', '.join(sorted(forbidden_tools))}")
    return post


def generate_sop_candidates(
    task_scores: list[dict], tasks: list[dict] | None = None,
) -> list[SOPCandidate]:
    """从 passed==True 的任务轨迹生成 SOP candidates。

    task_scores: eval report 中 task_results 的列表 (list[dict])
    tasks: 原始评测任务列表，用于获取 must_call_tools / forbidden_tools 等字段
    """
    # 建 task 查找表（如果提供）
    task_map: dict[str, dict] = {}
    if tasks:
        for t in tasks:
            task_map[t["task_id"]] = t

    # 只取通过的任务
    passed_scores = [s for s in task_scores if s.get("passed", False)]
    if not passed_scores:
        return []

    # 按聚合 key 分组
    groups: dict[tuple, list[dict]] = {}
    for s in passed_scores:
        tid = s.get("task_id", "?")
        tool_seq = tuple(s.get("tool_sequence", []))
        category = s.get("category", "unknown")
        intent_level = s.get("intent_level", "execute")
        domain = "airline"
        task_type = _infer_task_type(list(tool_seq))

        key = (domain, task_type, intent_level, category, tool_seq)
        groups.setdefault(key, []).append(s)

    candidates: list[SOPCandidate] = []
    for (domain, task_type, intent_level, category, tool_seq), group_scores in groups.items():
        seq_list = list(tool_seq)

        # 统计源信息
        source_task_ids = sorted(set(s.get("task_id", "?") for s in group_scores))
        source_trace_ids = sorted(set(
            s.get("trace_id", "") for s in group_scores if s.get("trace_id")
        ))
        success_count = len(group_scores)

        # 平均指标
        llm_calls_list = [s.get("llm_calls", 0) for s in group_scores if s.get("llm_calls")]
        tokens_list = [s.get("total_tokens") for s in group_scores if s.get("total_tokens") is not None]
        latency_list = [s.get("total_latency_ms", 0) for s in group_scores if s.get("total_latency_ms")]

        avg_llm_calls = sum(llm_calls_list) / len(llm_calls_list) if llm_calls_list else None
        avg_total_tokens = sum(tokens_list) / len(tokens_list) if tokens_list else None
        avg_latency_ms = sum(latency_list) / len(latency_list) if latency_list else None

        # 从原始 task 中收集 required_tools / forbidden_tools
        required_tools: list[str] = []
        forbidden_tools: list[str] = []
        for tid in source_task_ids:
            t = task_map.get(tid, {})
            for tool in t.get("must_call_tools", []):
                if tool not in required_tools:
                    required_tools.append(tool)
            for tool in t.get("forbidden_tools", []):
                if tool not in forbidden_tools:
                    forbidden_tools.append(tool)

        sop = SOPCandidate(
            sop_id=_sop_id(domain, task_type, intent_level, category, seq_list),
            domain=domain,
            task_type=task_type,
            intent_level=intent_level,
            category=category,
            tool_sequence=seq_list,
            required_tools=sorted(required_tools),
            forbidden_tools=sorted(forbidden_tools),
            response_obligations=_infer_response_obligations(intent_level, category),
            preconditions=_infer_preconditions(intent_level, category),
            postconditions=_infer_postconditions(seq_list, intent_level, required_tools, forbidden_tools),
            source_task_ids=source_task_ids,
            source_trace_ids=source_trace_ids,
            success_count=success_count,
            avg_llm_calls=round(avg_llm_calls, 2) if avg_llm_calls is not None else None,
            avg_total_tokens=round(avg_total_tokens, 1) if avg_total_tokens is not None else None,
            avg_latency_ms=round(avg_latency_ms, 1) if avg_latency_ms is not None else None,
            status="candidate",
        )
        candidates.append(sop)

    # 按 success_count 降序排列
    candidates.sort(key=lambda c: c.success_count, reverse=True)
    return candidates
