"""SOP Context Builder — 从 SOPMatch 列表生成 prompt 片段。"""
from app.sop.schema import SOPMatch


_SOP_SAFETY_DISCLAIMER = (
    "SOPs below are advisory examples from previous successful traces. "
    "Do not blindly follow SOPs. "
    "Policy Checker, user intent, and tool results override SOPs. "
    "Do not call state-changing tools for query_only or need_confirmation tasks."
)


def build_sop_context(matches: list[SOPMatch]) -> str:
    """从 SOPMatch 列表生成简洁 prompt 片段。空列表返回空字符串。"""
    if not matches:
        return ""

    lines: list[str] = []
    lines.append("## Reference SOPs (Advisory Only)")
    lines.append(_SOP_SAFETY_DISCLAIMER)
    lines.append("")

    for i, m in enumerate(matches, 1):
        s = m.sop
        seq = " → ".join(s.tool_sequence) if s.tool_sequence else "N/A"
        forbidden = ", ".join(s.forbidden_tools) if s.forbidden_tools else "N/A"
        obligations = ", ".join(s.response_obligations) if s.response_obligations else "N/A"
        lines.append(f"SOP {i}: {s.sop_id}")
        lines.append(f"  task_type: {s.task_type}")
        lines.append(f"  intent_level: {s.intent_level}")
        lines.append(f"  category: {s.category}")
        lines.append(f"  tool_sequence: {seq}")
        lines.append(f"  forbidden_tools: {forbidden}")
        lines.append(f"  response_obligations: {obligations}")
        lines.append(f"  success_count: {s.success_count}")
        lines.append("")

    return "\n".join(lines)
