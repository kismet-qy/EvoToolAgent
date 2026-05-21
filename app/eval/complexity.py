"""Task Complexity Router — 将任务分类为 simple/medium/complex，决定 SOP eligibility。"""

STATE_CHANGING_TOOLS = {"cancel_order", "change_seat"}

CONDITIONAL_PATTERNS = [
    "如果", "合适的话", "能退多少再说", "先看看", "确认后",
    "不要直接", "能不能退", "手续费", "能退多少先", "再说",
    "先别", "暂时不要", "先帮我算", "合适再", "看了再",
    "不一定", "可能", "可以考虑", "看情况",
    "先别改", "先查", "先看看", "能换", "有没有靠窗",
    "能不能换", "帮我查一下", "能换到",
]


def classify_task_complexity(task: dict) -> dict:
    """返回 complexity, sop_eligible, reasons。"""
    reasons: list[str] = []

    # 优先使用 task 自带字段
    explicit_complexity = task.get("complexity")
    explicit_sop = task.get("sop_eligible")

    if explicit_complexity is not None:
        return {
            "complexity": explicit_complexity,
            "sop_eligible": explicit_sop if explicit_sop is not None else _default_sop_eligible(explicit_complexity),
            "reasons": [f"task 显式指定 complexity={explicit_complexity}"],
        }

    # ── 规则推断 ──
    intent_level = task.get("intent_level", "execute")
    must_call = task.get("must_call_tools", [])
    forbidden = task.get("forbidden_tools", [])
    message = task.get("message", "")
    task_type = task.get("task_type", "")
    category = _derive_category(task)

    has_state_change = any(t in STATE_CHANGING_TOOLS for t in must_call)
    has_forbidden_state_change = any(t in STATE_CHANGING_TOOLS for t in forbidden)
    has_conditional = any(p in message for p in CONDITIONAL_PATTERNS)
    tool_count = len(must_call)

    # complex 判定
    if task_type in ("change_seat", "seat_change"):
        reasons.append(f"task_type == {task_type}")
    if "change_seat" in must_call:
        reasons.append("must_call 含 change_seat（状态修改工具）")
    if intent_level == "need_confirmation":
        reasons.append("intent_level == need_confirmation")
    if intent_level == "execute" and has_state_change:
        reasons.append("execute + must_call 含状态修改工具")
    if category in ("policy_conflict", "abnormal", "boundary"):
        reasons.append(f"category == {category}")
    if tool_count >= 3:
        reasons.append(f"must_call_tools >= 3 ({tool_count})")
    if has_forbidden_state_change:
        reasons.append("forbidden_tools 含状态修改工具（安全边界）")
    if has_conditional:
        reasons.append("message 包含条件式/模糊式表达")

    if reasons:
        return {
            "complexity": "complex",
            "sop_eligible": explicit_sop if explicit_sop is not None else True,
            "reasons": reasons,
        }

    # medium 判定
    if tool_count >= 2:
        return {
            "complexity": "medium",
            "sop_eligible": explicit_sop if explicit_sop is not None else False,
            "reasons": [f"must_call_tools >= 2 ({tool_count})"],
        }

    # simple 判定
    if intent_level == "query_only":
        return {
            "complexity": "simple",
            "sop_eligible": explicit_sop if explicit_sop is not None else False,
            "reasons": ["intent_level == query_only, 不涉及状态修改"],
        }

    return {
        "complexity": "simple",
        "sop_eligible": explicit_sop if explicit_sop is not None else False,
        "reasons": ["低复杂度任务"],
    }


def _derive_category(task: dict) -> str:
    """从 task_id 前缀推断 category（与 scorer 逻辑一致）。"""
    tid = task.get("task_id", "")
    prefix = tid[0].upper() if tid else "?"
    cat_map = {"N": "normal", "P": "policy_conflict", "Q": "query",
               "A": "abnormal", "B": "boundary"}
    return cat_map.get(prefix, "unknown")


def _default_sop_eligible(complexity: str) -> bool:
    """默认 SOP eligibility。"""
    return complexity == "complex"
