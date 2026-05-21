"""通用 Response Postprocessor — 状态修改类客服任务的回复义务检查。"""

CONFIRMATION_REQUIRED_INTENTS = {"need_confirmation"}

STATE_CHANGING_TOOLS = {"cancel_order", "change_seat"}

CONFIRMATION_PHRASES = [
    "确认", "请确认", "是否继续", "是否取消",
    "继续取消", "确认取消", "再次确认",
    "确认后", "再为您处理",
]

_TASK_SUFFIXES = {
    "cancel_order": "如需继续取消，请您确认后我再为您处理。",
    "change_seat": "如需继续换座，请您确认后我再为您处理。",
    "seat_change": "如需继续换座，请您确认后我再为您处理。",
}


def _get_suffix(task_type: str | None) -> str:
    return _TASK_SUFFIXES.get(task_type or "", "如需继续办理，请您确认后我再为您处理。")


def ensure_confirmation_prompt(
    final_answer: str,
    intent_level: str | None,
    tool_sequence: list[str] | None,
    task_type: str | None = None,
) -> str:
    if intent_level not in CONFIRMATION_REQUIRED_INTENTS:
        return final_answer or ""

    answer = final_answer or ""
    seq = tool_sequence or []

    if any(tool in STATE_CHANGING_TOOLS for tool in seq):
        return answer

    if any(phrase in answer for phrase in CONFIRMATION_PHRASES):
        return answer

    suffix = _get_suffix(task_type)
    return (answer.rstrip() + "\n\n" + suffix).strip()
