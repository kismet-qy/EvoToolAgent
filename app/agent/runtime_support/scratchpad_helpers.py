"""Scratchpad / merged context builders — extracted from airline_runtime.py.

Pure functions: read session state and build context dicts without mutation.
"""


def build_scratchpad_context(session: dict) -> dict:
    """从 deterministic session state 构建短期上下文（优先级高于 Mem0）。"""
    return {
        "last_order_id": session.get("last_order_id"),
        "last_resolved_order_source": session.get("last_resolved_order_source"),
        "last_flight_id": session.get("last_flight_id"),
        "last_flight_no": session.get("last_flight_no"),
        "last_origin": session.get("last_origin"),
        "last_destination": session.get("last_destination"),
        "last_workflow": session.get("last_workflow"),
        "last_topic": session.get("last_topic"),
        "last_route": session.get("last_route"),
        "last_action_type": session.get("last_action_type"),
        "last_recommended_seat": session.get("last_recommended_seat"),
        "last_seat_options_summary": session.get("last_seat_options_summary"),
        "last_refund_summary": session.get("last_refund_summary"),
        "last_unsupported_capability": session.get("last_unsupported_capability"),
        "pending_action": session.get("pending_action"),
        "last_grounded_state_summary": session.get("last_grounded_state_summary"),
    }


def build_merged_summary(scratchpad: dict, memory_context: dict) -> str:
    parts = []
    sid = scratchpad.get("last_order_id")
    if sid:
        parts.append(f"[session]订单:{sid}")
    mid = memory_context.get("recent_order_id")
    if mid and mid != sid:
        parts.append(f"[mem0]订单:{mid}")
    swf = scratchpad.get("last_workflow")
    if swf:
        parts.append(f"流程:{swf}")
    st = scratchpad.get("last_topic") or memory_context.get("recent_topic")
    if st:
        parts.append(f"话题:{st}")
    return "; ".join(parts) if parts else "无上下文"


def build_merged_context(scratchpad: dict, memory_context: dict) -> dict:
    """合并 session scratchpad + Mem0 memory_context。

    优先级: scratchpad > Mem0（DB 和 deterministic state 优先）。
    """
    merged = dict(memory_context)  # copy Mem0 fields
    # Scratchpad overrides Mem0 (session is more reliable)
    for key in ("last_order_id", "last_flight_id", "last_workflow", "last_topic",
                "last_recommended_seat", "last_seat_options_summary",
                "last_refund_summary"):
        val = scratchpad.get(key)
        if val:
            mem_key = f"recent_{key.removeprefix('last_')}"
            if not merged.get(mem_key):
                merged[mem_key] = val
            merged[f"session_{key}"] = val

    merged["session_context_used"] = bool(
        scratchpad.get("last_order_id") or scratchpad.get("last_workflow"))
    merged["merged_context_summary"] = build_merged_summary(scratchpad, memory_context)

    # Copy all scratchpad fields into merged for direct access
    merged["_scratchpad"] = scratchpad
    return merged
