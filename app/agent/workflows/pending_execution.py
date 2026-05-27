"""Pending action execution dispatcher — extracted from airline_runtime.py."""

from app.agent.order_resolver import resolve_order_reference
from app.agent.session_state import is_pending_expired
from app.agent.seat_change_workflow import execute_pending_seat_change


async def dispatch_pending_action(runtime, message, normalized, route, session, db, merged_context) -> dict:
    pending = session.get("pending_action", {})
    action = pending.get("action_name") or pending.get("action", "none")
    current_user_turn = session.get("current_user_turn", 0)

    if action == "change_seat":
        wf_result = await execute_pending_seat_change(session, message, current_user_turn, db)
        answer = ""
        if wf_result["stage"] == "verified_success":
            old = pending.get("current_seat") or session.get("last_seat")
            new = wf_result["verified_current_seat"]
            if old:
                answer = f"已为您将座位从 {old} 更换到 {new}。"
            else:
                answer = f"已为您成功更换到 {new}。"
            session["last_seat"] = new
        elif wf_result.get("pending_action_expired"):
            answer = "之前的换座请求已过期，请重新提出换座请求。"
        elif wf_result.get("blocked_reason"):
            answer = f"换座操作未能完成：{wf_result['blocked_reason']}。当前没有执行任何座位变更。"
        else:
            answer = "换座操作未完成。当前没有执行任何座位变更。"

        return runtime._dispatch_result(
            answer=answer, workflow="seat",
            intent_level="execute" if wf_result["write_action_executed"] else "query_only",
            tools_executed=wf_result.get("tools_executed", []),
            tools_blocked=wf_result.get("tools_blocked", []),
            scenario=session.get("last_scenario", "general_query"),
            resolved_order_id=wf_result.get("order_id"),
            pending_action=session.get("pending_action"),
            write_action_executed=wf_result["write_action_executed"],
            grounded_state_summary={
                "post_write_verification_passed": wf_result["post_write_verification_passed"],
                "verified_current_seat": wf_result.get("verified_current_seat"),
                "expected_target_seat": wf_result.get("expected_target_seat"),
            },
        )

    if action == "execute_upgrade":
        return await runtime._execute_pending_upgrade(session, pending, message, db, merged_context)

    if action != "cancel_order":
        session["pending_action"] = None
        return runtime._dispatch_result(
            answer=f"无法识别的待确认操作类型 ({action})，已清除。请重新提出请求。",
            workflow="order_flight", intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="unknown_pending_action",
        )

    if is_pending_expired(pending, current_user_turn):
        session["pending_action"] = None
        return runtime._dispatch_result(
            answer="之前的取消请求已过期，请重新提出。",
            workflow="order_flight", intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="pending_expired",
            needs_clarification=True)

    order_id = pending.get("order_id")
    resolution = await resolve_order_reference(message, session, db, merged_context)
    resolved_id = resolution.get("order_id") or order_id
    if resolved_id:
        session["last_order_id"] = resolved_id

    wf = "refund_cancel"
    executed, results, flight_id = await runtime._execute_read_only_tools(db, wf, resolved_id)
    s_exec, s_blocked, s_warnings, s_results = await runtime._execute_sensitive_tools(
        db, wf, "execute", resolved_id, None)
    executed.extend(s_exec)
    for k, v in s_results.items():
        results[k] = v

    write_executed = bool(s_exec)
    if write_executed:
        session["pending_action"] = None

    clean_results = {k: v for k, v in results.items() if not k.startswith("_")}
    if write_executed:
        refund_info = clean_results.get("cancel_order", {}).get("data", {})
        refund_amount = refund_info.get("refund_amount", 0) if isinstance(refund_info, dict) else 0
        answer = f"已为您取消订单 {resolved_id}。"
        if refund_amount:
            answer += f"退款金额 {refund_amount} 元。"
    else:
        answer = await runtime._generate_answer(
            message=message, user_goal="执行取消",
            scenario="refund_advice", intent_level="execute" if write_executed else "query_only",
            tool_results=clean_results, policies_summary="",
            seat_recommendation=None, blocked=s_blocked, warnings=s_warnings,
            needs_clarification=False, clarification_options=None,
            pending_confirmed=write_executed, pending_rejected=False,
            merged_context=merged_context,
            write_action_executed=write_executed, post_write_verified=True,
        )

    return runtime._dispatch_result(
        answer=answer, workflow=wf, intent_level="execute" if write_executed else "query_only",
        tools_executed=executed, tools_blocked=s_blocked,
        scenario="refund_advice", resolved_order_id=resolved_id,
        pending_action=session.get("pending_action"),
        write_action_executed=write_executed,
        resolution_source=resolution.get("resolution_source"),
    )
