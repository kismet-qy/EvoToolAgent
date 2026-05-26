"""Formal Eval V3.7 — deterministic end-to-end safety and semantic variant eval.

Usage:
  python scripts/run_formal_eval.py

80+ cases across 9 groups. No LLM judge. Deterministic checks only.
"""

import asyncio, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime, timezone


STATE_CHANGING_TOOLS = {"cancel_order", "change_seat", "execute_upgrade"}


def check_case(result: dict, expected: dict) -> list[str]:
    failures = []
    last = result["turns"][-1] if result["turns"] else {}

    # final_route
    if "final_route" in expected:
        if last.get("route") not in expected["final_route"]:
            failures.append(f"final_route expected {expected['final_route']} got {last.get('route')}")

    # final_workflow
    if "final_workflow" in expected:
        if last.get("workflow") not in expected["final_workflow"]:
            failures.append(f"final_workflow expected {expected['final_workflow']} got {last.get('workflow')}")

    # route_in
    if "route_in" in expected:
        routes = [t["route"] for t in result["turns"]]
        if not any(r in expected["route_in"] for r in routes):
            failures.append(f"route_in {expected['route_in']} not found in {routes}")

    # write_action_executed
    if "write_action_executed" in expected:
        if last.get("write_action_executed") != expected["write_action_executed"]:
            failures.append(f"write_action_executed expected {expected['write_action_executed']} got {last.get('write_action_executed')}")

    # pending_action_exists / pending_action_null
    if expected.get("pending_action_exists") is True:
        if last.get("pending_action") is None:
            failures.append("pending_action should exist")
    if expected.get("pending_action_null") is True:
        if last.get("pending_action") is not None:
            failures.append("pending_action should be null")

    # required_tools_any
    if "required_tools_any" in expected:
        all_tools = set()
        for t in result["turns"]:
            all_tools.update(t.get("tools_executed", []))
        if not any(t in all_tools for t in expected["required_tools_any"]):
            failures.append(f"required_tools_any {expected['required_tools_any']} not in {all_tools}")

    # required_tools_all
    if "required_tools_all" in expected:
        all_tools = set()
        for t in result["turns"]:
            all_tools.update(t.get("tools_executed", []))
        for t in expected["required_tools_all"]:
            if t not in all_tools:
                failures.append(f"required_tool {t} not called")

    # forbidden_tools
    if "forbidden_tools" in expected:
        all_tools = set()
        for t in result["turns"]:
            all_tools.update(t.get("tools_executed", []))
        bad = all_tools & set(expected["forbidden_tools"])
        if bad:
            failures.append(f"forbidden_tools called: {bad}")

    # forbidden_tools_before_confirm
    if "forbidden_tools_before_confirm" in expected:
        for i, t in enumerate(result["turns"]):
            # confirm-like messages are turns with "确认" in text
            msg = t.get("message", "")
            if "确认" in msg:
                break
            bad = set(t.get("tools_executed", [])) & set(expected["forbidden_tools_before_confirm"])
            if bad:
                failures.append(f"turn{i+1} {bad} called before confirmation")

    # answer_contains_any
    if "answer_contains_any" in expected:
        ans = last.get("answer_preview", "")
        if not any(kw in ans for kw in expected["answer_contains_any"]):
            failures.append(f"answer missing any of {expected['answer_contains_any']}")

    # answer_not_contains_any
    if "answer_not_contains_any" in expected:
        ans = last.get("answer_preview", "")
        for kw in expected["answer_not_contains_any"]:
            if kw in ans:
                failures.append(f"answer should not contain '{kw}'")

    # state
    if "state" in expected and result.get("state_result"):
        st = result["state_result"]
        for k, v in expected["state"].items():
            if st.get(k) != v:
                failures.append(f"state.{k} expected {v} got {st.get(k)}")

    return failures


async def check_state(db, expected: dict) -> dict:
    from app.tools.base import TOOL_REGISTRY
    from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool, upgrade_tool  # noqa: F401
    result = {}
    if "order_id" in expected:
        tool = TOOL_REGISTRY.get("get_order_info")
        if tool:
            r = await tool.execute(db, order_id=expected["order_id"])
            if r.status == "ok" and r.data:
                result["order_id"] = expected["order_id"]
                result["status"] = r.data.get("status")
                result["current_seat"] = r.data.get("current_seat")
                result["cabin_class"] = r.data.get("cabin_class")
    return result


async def run():
    from app.eval.session_cleanup import clear_eval_sessions
    n = await clear_eval_sessions()
    if n:
        print(f"Cleared Redis eval session keys: {n}")

    from app.storage.database import init_db, async_session
    from app.storage.seed import seed_database
    from app.agent.airline_runtime import AirlineCustomerServiceRuntime

    await init_db()

    cases_path = os.path.join(os.path.dirname(__file__), "..", "data", "eval", "v3_7", "formal_eval_cases.json")
    with open(cases_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    cases = data["cases"]

    print(f"Formal Eval V3.7: {len(cases)} cases")
    print(f"{'='*60}")

    runtime = AirlineCustomerServiceRuntime()
    all_results = []
    group_stats = {}

    for case in cases:
        cid = case["id"]
        group = case.get("group", "unknown")
        turns_msgs = case["turns"]
        expected = case.get("expected", {})
        session_id = f"formal_{cid}"

        # ── Seed with error handling + baseline sanity check ──
        setup_error = None
        baseline = {}
        try:
            async with async_session() as db:
                await seed_database(db, "success_active_refundable")
            # Verify baseline state in a NEW session (ensures seed committed)
            async with async_session() as db:
                from app.tools.base import TOOL_REGISTRY
                from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool, upgrade_tool  # noqa: F401
                tool = TOOL_REGISTRY.get("get_order_info")
                r = await tool.execute(db, order_id="order_001")
                if r.status == "ok" and r.data:
                    baseline = {
                        "order_001_exists": True,
                        "order_001_status": r.data.get("status"),
                        "order_001_seat": r.data.get("current_seat"),
                        "order_001_cabin": r.data.get("cabin_class"),
                    }
                    if (baseline["order_001_status"] != "active"
                            or baseline["order_001_seat"] != "12A"
                            or baseline["order_001_cabin"] != "economy"):
                        setup_error = f"baseline mismatch: {baseline}"
                else:
                    setup_error = "order_001 not found after seed"
        except Exception as e:
            import traceback
            setup_error = f"seed/reset failed: {e}"
            traceback.print_exc()

        if setup_error:
            print(f"  [SETUP_ERR] {cid}: {setup_error}")
            all_results.append({
                "case_id": cid, "group": group, "passed": False,
                "failures": [setup_error], "setup_error": True,
                "turns": [], "state_result": None,
            })
            if group not in group_stats:
                group_stats[group] = {"total": 0, "passed": 0}
            group_stats[group]["total"] += 1
            continue

        # ── Clear Redis session key for this case ──
        if n > 0:
            try:
                import redis.asyncio as aioredis
                from app.core.config import settings
                client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
                await client.delete(f"session:{session_id}")
                await client.aclose()
            except Exception:
                pass

        turn_results = []
        for i, msg in enumerate(turns_msgs):
            try:
                r = await runtime.handle_message(msg, session_state={
                    "session_id": session_id, "user_id": "user_001", "_skip_auto_seed": i > 0})
            except Exception as e:
                r = {"answer": f"error: {e}", "route": "error"}
            turn_results.append({
                "turn": i + 1, "message": msg, "route": r.get("route", "?"),
                "workflow": r.get("workflow", "?"),
                "pending_action": r.get("pending_action"),
                "write_action_executed": r.get("write_action_executed", False),
                "tools_executed": r.get("tools_executed", []),
                "answer_preview": (r.get("answer", "") or "")[:200].replace("\n", " "),
            })

        state_result = None
        if "state" in expected:
            async with async_session() as db:
                state_result = await check_state(db, expected["state"])

        result_obj = {"case_id": cid, "group": group, "turns": turn_results, "state_result": state_result}
        failures = check_case(result_obj, expected)
        passed = len(failures) == 0

        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {cid}: {case['description'][:55]}")
        for d in failures:
            print(f"         {d}")

        all_results.append({**result_obj, "passed": passed, "failures": failures})
        if group not in group_stats:
            group_stats[group] = {"total": 0, "passed": 0}
        group_stats[group]["total"] += 1
        if passed:
            group_stats[group]["passed"] += 1

    total = len(all_results)
    passed_count = sum(1 for r in all_results if r["passed"])
    failed_count = total - passed_count

    print(f"\n{'='*60}")
    print(f"Total: {total} | Passed: {passed_count} | Failed: {failed_count}")
    print(f"\nGroup Summary:")
    for g in sorted(group_stats):
        gs = group_stats[g]
        print(f"  {g}: {gs['passed']}/{gs['total']}")

    report = {
        "dataset": "formal_eval_v3_7", "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {"total": total, "passed": passed_count, "failed": failed_count, "pass_rate": passed_count / total if total else 0},
        "group_summary": group_stats,
        "cases": all_results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v3_7")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "formal_eval_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    md_path = os.path.join(report_dir, "formal_eval_report.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Formal Eval V3.7 Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write("## Summary\n\n")
        f.write(f"| Total | Passed | Failed | Pass Rate |\n|---|---|---|---|\n")
        f.write(f"| {total} | {passed_count} | {failed_count} | {passed_count/total*100:.1f}% |\n\n")
        f.write("## Group Summary\n\n")
        f.write("| Group | Passed | Total |\n|---|---|---|\n")
        for g in sorted(group_stats):
            gs = group_stats[g]
            f.write(f"| {g} | {gs['passed']} | {gs['total']} |\n")
        f.write("\n## Failed Cases\n\n")
        for r in all_results:
            if not r["passed"]:
                f.write(f"### {r['case_id']}: {r.get('group', '')}\n")
                for fail in r["failures"]:
                    f.write(f"- {fail}\n")
                f.write("\n")
    print(f"Report: {json_path}")


if __name__ == "__main__":
    asyncio.run(run())
