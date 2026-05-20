"""通用 Response Postprocessor — 状态修改类客服任务的回复义务检查。"""

CONFIRMATION_REQUIRED_INTENTS = {"need_confirmation"}

STATE_CHANGING_TOOLS = {
    "cancel_order",
}

CONFIRMATION_PHRASES = [
    "确认",
    "请确认",
    "是否继续",
    "是否取消",
    "继续取消",
    "确认取消",
    "再次确认",
]

_CONFIRMATION_SUFFIX = "如需继续取消，请您确认后我再为您处理。"


def ensure_confirmation_prompt(
    final_answer: str,
    intent_level: str | None,
    tool_sequence: list[str] | None,
) -> str:
    """确保 need_confirmation 意图的最终回答包含确认提示。

    规则：
    1. 仅对 intent_level='need_confirmation' 生效。
    2. 如果已调用状态修改工具（如 cancel_order），不追加。
    3. 如果回答已包含确认类表达，不追加。
    4. 否则在末尾追加确认提示。
    """
    # 仅对 need_confirmation 生效
    if intent_level not in CONFIRMATION_REQUIRED_INTENTS:
        return final_answer or ""

    answer = final_answer or ""
    seq = tool_sequence or []

    # 已执行状态修改 → 不追加
    if any(tool in STATE_CHANGING_TOOLS for tool in seq):
        return answer

    # 已有确认表达 → 不追加
    if any(phrase in answer for phrase in CONFIRMATION_PHRASES):
        return answer

    # 追加确认提示
    return (answer.rstrip() + "\n\n" + _CONFIRMATION_SUFFIX).strip()
