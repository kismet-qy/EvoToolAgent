"""Response result builder — extracted from airline_runtime.py.

Pure factory function: builds the standard dispatch result dict.
No side effects. No mutation.
"""


def build_dispatch_result(
    answer, workflow="order_flight", intent_level="query_only",
    tools_executed=None, tools_blocked=None, scenario="general_query",
    resolved_order_id=None, policies_used=None, pending_action=None,
    write_action_executed=False, needs_clarification=False,
    clarification_options=None, grounded_state_summary=None,
    resolution_source=None,
):
    return {
        "answer": answer, "workflow": workflow, "intent_level": intent_level,
        "scenario": scenario, "resolved_order_id": resolved_order_id,
        "policies_used": policies_used or [],
        "tools_executed": tools_executed or [],
        "tools_blocked": tools_blocked or [],
        "pending_action": pending_action,
        "write_action_executed": write_action_executed,
        "needs_clarification": needs_clarification,
        "clarification_options": clarification_options,
        "grounded_state_summary": grounded_state_summary or {},
        "resolution_source": resolution_source,
    }
