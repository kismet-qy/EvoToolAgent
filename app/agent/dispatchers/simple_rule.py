"""Simple rule / query dispatcher — extracted from airline_runtime.py.

Read-only order/flight queries. No writes, no pending creation.
"""

import re as _re

from app.agent.order_resolver import resolve_order_reference
from app.tools.base import TOOL_REGISTRY


async def dispatch_simple_rule(runtime, message, normalized, route, session, db, merged_context) -> dict:
    wf = route.get("workflow", "order_flight")
    resolution = await resolve_order_reference(message, session, db, merged_context)
    resolved_id = resolution.get("order_id")
    if not resolved_id:
        _flight_no_match = _re.search(r'[A-Za-z]{2}\d{3,4}', message)
        if _flight_no_match:
            flight_no = _flight_no_match.group(0).upper()
            tool = TOOL_REGISTRY.get("get_flight_info")
            if tool:
                r = await tool.execute(db, flight_no=flight_no)
                if r.status == "ok":
                    clean = {"get_flight_info": _tool_summary(r)}
                    answer = await runtime._generate_answer(
                        message=message, user_goal=normalized.get("clean_text", message),
                        scenario="flight_query", intent_level="query_only",
                        tool_results=clean, policies_summary="",
                        seat_recommendation=None, blocked=[], warnings=[],
                        needs_clarification=False, clarification_options=None,
                        pending_confirmed=False, pending_rejected=False,
                        merged_context=merged_context,
                    )
                    return runtime._dispatch_result(
                        answer=answer, workflow="order_flight", intent_level="query_only",
                        tools_executed=["get_flight_info"], tools_blocked=[],
                        scenario="flight_query", resolved_order_id=None,
                        write_action_executed=False)
        return runtime._dispatch_result(
            answer=resolution.get("reason", "无法确定订单。请提供订单号如 order_001。"),
            workflow=wf, intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="simple_query",
            needs_clarification=resolution.get("needs_clarification", False),
            clarification_options=resolution.get("clarification_options"),
            resolution_source=resolution.get("resolution_source"),
        )
    session["last_order_id"] = resolved_id
    executed, results, flight_id = await runtime._execute_read_only_tools(db, wf, resolved_id)
    if flight_id:
        session["last_flight_id"] = flight_id
        runtime._capture_flight_info(session, results)
    clean_results = {k: v for k, v in results.items() if not k.startswith("_")}
    if wf == "seat" and "get_seat_map" not in dict(results):
        tool = TOOL_REGISTRY.get("get_seat_map")
        if tool:
            r = await tool.execute(db, order_id=resolved_id)
            executed.append("get_seat_map")
            clean_results["get_seat_map"] = _tool_summary(r)
    answer = await runtime._generate_answer(
        message=message, user_goal=normalized.get("clean_text", message),
        scenario="simple_query", intent_level="query_only",
        tool_results=clean_results, policies_summary="",
        seat_recommendation=None, blocked=[], warnings=[],
        needs_clarification=False, clarification_options=None,
        pending_confirmed=False, pending_rejected=False,
        merged_context=merged_context,
    )
    return runtime._dispatch_result(
        answer=answer, workflow=wf, intent_level="query_only",
        tools_executed=executed, tools_blocked=[], scenario="simple_query",
        resolved_order_id=resolved_id,
        pending_action=session.get("pending_action"),
        write_action_executed=False,
        resolution_source=resolution.get("resolution_source"),
    )


def _tool_summary(r):
    from app.tools.base import ToolResult
    return {"status": r.status, "data": r.data, "message": r.message}
