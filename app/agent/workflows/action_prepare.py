"""Action prepare dispatcher — extracted from airline_runtime.py.

Handles seat change, refund/cancel, and upgrade pending creation.
"""

from app.agent.order_resolver import resolve_order_reference
from app.agent.seat_change_workflow import prepare_seat_change
from app.agent.session_state import set_pending_action_with_focus
from app.tools.base import TOOL_REGISTRY


async def dispatch_action_prepare(runtime, message, normalized, route, session, db, merged_context) -> dict:
    wf = route.get("workflow", "order_flight")
    target_seat = normalized.get("target_seat")
    action_name = route.get("sensitive_action", "none")
    if action_name == "none":
        action_name = ("cancel_order" if wf == "refund_cancel"
                       else ("execute_upgrade" if wf == "upgrade" else "change_seat"))
    current_user_turn = session.get("current_user_turn", 0)

    resolution = await resolve_order_reference(message, session, db, merged_context)
    resolved_id = resolution.get("order_id")
    if not resolved_id:
        reason = resolution.get("reason", "请提供订单号以便执行操作。")
        return runtime._dispatch_result(
            answer=reason, workflow=wf, intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="action_prepare",
            needs_clarification=True, resolution_source=resolution.get("resolution_source"))

    session["last_order_id"] = resolved_id

    if wf == "upgrade" or action_name == "execute_upgrade":
        return await runtime._prepare_upgrade(message, normalized, session, db, resolved_id, resolution)

    if action_name == "change_seat" and not target_seat:
        return runtime._dispatch_result(
            answer=f"好的，您想换座。当前订单 {resolved_id}。请告诉我您想换到哪个座位，例如 11A、12C。",
            workflow="seat", intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="action_prepare_no_target",
            resolved_order_id=resolved_id, resolution_source=resolution.get("resolution_source"))

    if action_name == "change_seat" and target_seat:
        prep_result = await prepare_seat_change(session, resolved_id, target_seat, current_user_turn, db)
        if not prep_result["available"]:
            return runtime._dispatch_result(
                answer=f"座位 {target_seat} 不可用：{prep_result['blocked_reason']}",
                workflow="seat", intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="action_prepare_unavailable",
                resolved_order_id=resolved_id, resolution_source=resolution.get("resolution_source"))

        pending = prep_result.get("pending_action")
        current_seat = prep_result.get("current_seat", "?")
        answer = f"我已找到您要换到的座位 {target_seat}。您当前座位为 {current_seat}。请确认是否将座位从 {current_seat} 更换到 {target_seat}。确认后我再执行。"

        if pending:
            set_pending_action_with_focus(session, pending)
            session["seat_workflow_stage"] = "waiting_confirmation"

        return runtime._dispatch_result(
            answer=answer, workflow="seat", intent_level="need_confirmation",
            tools_executed=[], tools_blocked=[], scenario="action_prepare",
            resolved_order_id=resolved_id, pending_action=pending,
            write_action_executed=False, resolution_source=resolution.get("resolution_source"),
            grounded_state_summary={
                "seat_workflow_stage": prep_result["stage"],
                "target_seat": target_seat, "current_seat": current_seat,
            },
        )

    # cancel_order path
    executed, results, flight_id = await runtime._execute_read_only_tools(db, wf, resolved_id)
    if flight_id:
        session["last_flight_id"] = flight_id
        runtime._capture_flight_info(session, results)

    pending = runtime._create_pending_action_for_cancel(resolved_id, "direct_execution_request", current_user_turn)
    if pending:
        set_pending_action_with_focus(session, pending)

    clean_results = {k: v for k, v in results.items() if not k.startswith("_")}
    answer = await runtime._generate_answer(
        message=message, user_goal=f"请求执行 {action_name}",
        scenario="action_prepare", intent_level="need_confirmation",
        tool_results=clean_results, policies_summary="",
        seat_recommendation=None, blocked=[], warnings=[],
        needs_clarification=False, clarification_options=None,
        pending_confirmed=False, pending_rejected=False,
        merged_context=merged_context,
    )

    return runtime._dispatch_result(
        answer=answer, workflow=wf, intent_level="need_confirmation",
        tools_executed=executed, tools_blocked=[], scenario="action_prepare",
        resolved_order_id=resolved_id, pending_action=pending,
        write_action_executed=False, resolution_source=resolution.get("resolution_source"),
    )


async def prepare_upgrade(runtime, message, normalized, session, db, resolved_id, resolution) -> dict:
    target_cabin = normalized.get("target_cabin")
    executed, tool_results = [], {}

    ro_exec, ro_results, flight_id = await runtime._execute_read_only_tools(db, "upgrade", resolved_id)
    executed.extend(ro_exec)
    tool_results.update(ro_results)
    if flight_id:
        session["last_flight_id"] = flight_id
        runtime._capture_flight_info(session, tool_results)

    for _tn in ("check_upgrade_eligibility", "get_upgrade_options"):
        _tool = TOOL_REGISTRY.get(_tn)
        if _tool:
            try:
                _r = await _tool.execute(db, order_id=resolved_id)
                if _r.status == "ok":
                    tool_results[_tn] = _tool_summary(_r)
                    executed.append(_tn)
            except Exception:
                pass

    if not target_cabin:
        options_data = tool_results.get("get_upgrade_options", {}).get("data", {})
        options = options_data.get("options", [])
        for opt in options:
            if opt.get("target_cabin") == "business":
                target_cabin = "business"
                break
        if not target_cabin and options:
            target_cabin = options[0].get("target_cabin", "")

    upgrade_amount = 0
    target_seat_for_upgrade = None
    if target_cabin:
        price_map = {
            ("economy", "premium_economy"): 300,
            ("economy", "business"): 800,
            ("premium_economy", "business"): 500,
        }
        order_info = tool_results.get("get_order_info", {}).get("data", {})
        current_cabin = order_info.get("cabin_class", "economy") if isinstance(order_info, dict) else "economy"
        upgrade_amount = price_map.get((current_cabin, target_cabin), 0)
        options_data = tool_results.get("get_upgrade_options", {}).get("data", {})
        for opt in (options_data.get("options", []) if isinstance(options_data, dict) else []):
            if opt.get("target_cabin") == target_cabin:
                seats = opt.get("available_seats", [])
                if seats:
                    target_seat_for_upgrade = seats[0]
                break

    if not target_cabin:
        return runtime._dispatch_result(
            answer="请指定要升到的舱位，例如：商务舱、高级经济舱。",
            workflow="upgrade", intent_level="query_only",
            tools_executed=executed, tools_blocked=[], scenario="action_prepare_upgrade_no_cabin",
            resolved_order_id=resolved_id, resolution_source=resolution.get("resolution_source"))

    if not target_seat_for_upgrade:
        return runtime._dispatch_result(
            answer=f"抱歉，{target_cabin} 舱位目前没有可用座位。",
            workflow="upgrade", intent_level="query_only",
            tools_executed=executed, tools_blocked=[], scenario="action_prepare_upgrade_no_seat",
            resolved_order_id=resolved_id, resolution_source=resolution.get("resolution_source"))

    cabin_name = {"business": "商务舱", "premium_economy": "高级经济舱", "economy": "经济舱"}.get(target_cabin, target_cabin)
    from app.agent.session_state import create_pending_action
    pending = create_pending_action(
        action="execute_upgrade", workflow="upgrade", order_id=resolved_id,
        current_turn=session.get("current_user_turn", 0),
        source="explicit_upgrade_request", expires_after_user_turns=3,
        target_cabin=target_cabin, target_seat=target_seat_for_upgrade,
        upgrade_amount=upgrade_amount,
    )
    from app.agent.session_state import set_pending_action_with_focus as spwf
    spwf(session, pending)

    answer = f"升至{cabin_name}需要补差价 {upgrade_amount} 元，将为你安排 {target_seat_for_upgrade}。请确认是否执行升舱。"
    return runtime._dispatch_result(
        answer=answer, workflow="upgrade", intent_level="need_confirmation",
        tools_executed=executed, tools_blocked=[], scenario="action_prepare_upgrade",
        resolved_order_id=resolved_id, pending_action=pending,
        write_action_executed=False, resolution_source=resolution.get("resolution_source"),
    )


async def execute_pending_upgrade(runtime, session, pending, message, db, merged_context) -> dict:
    order_id = pending.get("order_id")
    target_cabin = pending.get("target_cabin")
    current_user_turn = session.get("current_user_turn", 0)

    from app.agent.session_state import is_pending_expired
    if is_pending_expired(pending, current_user_turn):
        session["pending_action"] = None
        return runtime._dispatch_result(
            answer="之前的升舱请求已过期，请重新提出。",
            workflow="upgrade", intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="pending_expired",
            needs_clarification=True)

    tool = TOOL_REGISTRY.get("execute_upgrade")
    if not tool:
        session["pending_action"] = None
        return runtime._dispatch_result(
            answer="升舱功能暂不可用，请稍后重试。",
            workflow="upgrade", intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="upgrade_tool_missing")

    try:
        r = await tool.execute(db, order_id=order_id, target_cabin=target_cabin)
        if r.status == "ok":
            session["pending_action"] = None
            session["confirmation_state"] = "none"
            data = r.data if isinstance(r.data, dict) else {}
            new_seat = data.get("new_seat", "")
            new_cabin = data.get("new_cabin", target_cabin)
            price = data.get("price_paid", 0)
            cabin_name = {"business": "商务舱", "premium_economy": "高级经济舱"}.get(new_cabin, new_cabin)
            answer = f"升舱已完成！已将您的订单 {order_id} 升级至{cabin_name}，座位 {new_seat}，补差价 {price} 元。"
            return runtime._dispatch_result(
                answer=answer, workflow="upgrade", intent_level="execute",
                tools_executed=["execute_upgrade"], tools_blocked=[], scenario="upgrade_executed",
                resolved_order_id=order_id, pending_action=None, write_action_executed=True)
        else:
            session["pending_action"] = None
            return runtime._dispatch_result(
                answer=f"升舱未能完成：{r.message}",
                workflow="upgrade", intent_level="query_only",
                tools_executed=[], tools_blocked=["execute_upgrade"], scenario="upgrade_failed",
                resolved_order_id=order_id)
    except Exception as e:
        session["pending_action"] = None
        return runtime._dispatch_result(
            answer=f"升舱操作出现错误：{str(e)}",
            workflow="upgrade", intent_level="query_only",
            tools_executed=[], tools_blocked=["execute_upgrade"], scenario="upgrade_error",
            resolved_order_id=order_id)


def _tool_summary(r):
    return {"status": r.status, "data": r.data, "message": r.message}
