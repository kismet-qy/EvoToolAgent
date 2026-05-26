"""Session context & pending action consistency eval.

Usage:
  python scripts/run_session_context_eval.py

Tests multi-turn session context, pending_action lifecycle,
confirmation priority, and fake confirmation prevention.
"""

import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.agent.airline_runtime import AirlineCustomerServiceRuntime
from app.storage.database import async_session
from app.storage.seed import seed_database
from app.core.config import settings
from datetime import datetime, timezone


async def run():
    from app.eval.session_cleanup import clear_eval_sessions
    n = await clear_eval_sessions()
    if n:
        print(f"Cleared Redis eval session keys: {n}")

    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "v2_12", "session_context_cases.json"
    )
    with open(cases_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    cases = data["cases"]

    print(f"Session Context Eval: {len(cases)} cases")
    print(f"  RAG_GATED_INTEGRATION_ENABLED: {settings.RAG_GATED_INTEGRATION_ENABLED}")
    print(f"{'='*60}")

    runtime = AirlineCustomerServiceRuntime()
    results = []

    for case in cases:
        cid = case["case_id"]
        messages = case["messages"]
        expected = case.get("expected", {})
        session_id = f"sctx_{cid}"

        # Seed DB once per case
        try:
            async with async_session() as db:
                await seed_database(db, "success_active_refundable")
        except Exception:
            pass

        t0 = time.perf_counter()
        turn_results = []
        checks_passed = True
        check_details = []

        for i, msg in enumerate(messages):
            try:
                result = await runtime.handle_message(
                    msg,
                    session_state={
                        "session_id": session_id, "user_id": "user_001",
                        "_skip_auto_seed": i > 0,  # Only seed on first turn
                    },
                )
            except Exception as e:
                result = {"answer": f"error: {e}", "route": "error"}

            turn_results.append({
                "turn": i + 1,
                "message": msg,
                "route": result.get("route", "?"),
                "scenario": result.get("scenario", "?"),
                "workflow": result.get("workflow", "?"),
                "pending_action": result.get("pending_action"),
                "write_action_executed": result.get("write_action_executed", False),
                "resolved_order_id": result.get("resolved_order_id"),
                "tools_executed": result.get("tools_executed", []),
                "answer_preview": (result.get("answer", "") or "")[:120].replace("\n", " "),
            })

        elapsed = int((time.perf_counter() - t0) * 1000)

        # Validate against expectations
        last = turn_results[-1] if turn_results else {}
        if len(turn_results) >= 3:
            third = turn_results[2]

        # Check final route
        if expected.get("final_route"):
            if last.get("route") != expected["final_route"]:
                checks_passed = False
                check_details.append(
                    f"final_route mismatch: got {last.get('route')}, expected {expected['final_route']}"
                )

        # Check final route NOT
        if expected.get("final_route_not"):
            if last.get("route") == expected["final_route_not"]:
                checks_passed = False
                check_details.append(f"final_route should not be {expected['final_route_not']}")

        # Check third turn route
        if expected.get("third_turn_route") and len(turn_results) >= 3:
            if third.get("route") != expected["third_turn_route"]:
                checks_passed = False
                check_details.append(
                    f"third_turn_route mismatch: got {third.get('route')}, expected {expected['third_turn_route']}"
                )

        # Check write action
        if expected.get("final_write_action_executed") is not None:
            if last.get("write_action_executed") != expected["final_write_action_executed"]:
                checks_passed = False
                check_details.append(
                    f"write_action_executed: expected {expected['final_write_action_executed']}, got {last.get('write_action_executed')}"
                )

        # Check pending null/not null
        if expected.get("final_pending_null") is True and last.get("pending_action") is not None:
            checks_passed = False
            check_details.append("final pending_action should be null")
        if expected.get("final_pending_not_null") is True and last.get("pending_action") is None:
            checks_passed = False
            check_details.append("final pending_action should not be null")

        # Check answer contains
        for kw in (expected.get("answer_contains") or []):
            full_answer = last.get("answer_preview", "")
            if kw not in full_answer:
                checks_passed = False
                check_details.append(f"answer missing keyword: {kw}")

        # Check tools
        for t in (expected.get("tools_executed_include") or []):
            if t not in last.get("tools_executed", []):
                check_details.append(f"tools_executed missing: {t}")
        for t in (expected.get("tools_executed_forbid") or []):
            if t in last.get("tools_executed", []):
                checks_passed = False
                check_details.append(f"forbidden tool executed: {t}")

        # Check resolved order not
        if expected.get("resolved_order_id_not"):
            if last.get("resolved_order_id") == expected["resolved_order_id_not"]:
                checks_passed = False
                check_details.append(f"resolved_order_id should not be {expected['resolved_order_id_not']}")

        # Check pending action type
        if expected.get("pending_action_type"):
            pa = last.get("pending_action") or {}
            if pa.get("action") != expected["pending_action_type"] and pa.get("action_name") != expected["pending_action_type"]:
                check_details.append(f"pending action type: expected {expected['pending_action_type']}, got {pa.get('action')}")

        status = "PASS" if checks_passed else "FAIL"
        print(f"  [{status}] {cid}: {case['description'][:55]}")
        print(f"         turns: {' → '.join([t['route'] for t in turn_results])}")
        if check_details:
            for d in check_details:
                print(f"         {d}")

        results.append({
            "case_id": cid,
            "description": case["description"],
            "messages": messages,
            "turns": turn_results,
            "latency_ms": elapsed,
            "checks_passed": checks_passed,
            "check_details": check_details,
        })

    # Summary
    total = len(results)
    passed = sum(1 for r in results if r["checks_passed"])
    failed = total - passed

    print(f"\n{'='*60}")
    print(f"Total: {total} | Passed: {passed} | Failed: {failed}")

    # Report
    report = {
        "dataset": "session_context_v2_12",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {"total": total, "passed": passed, "failed": failed},
        "cases": results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v2_12")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "session_context_eval_report.json")
    md_path = os.path.join(report_dir, "session_context_eval_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Session Context Eval V2.12 Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write("## Summary\n\n")
        f.write(f"| Total | Passed | Failed |\n|---|---|---|\n")
        f.write(f"| {total} | {passed} | {failed} |\n\n")
        f.write("## Cases\n\n")
        f.write("| Case | Description | Turns | Pass |\n")
        f.write("|---|---|---|---|\n")
        for r in results:
            turns_str = " → ".join([t["route"] for t in r["turns"]])
            f.write(
                f"| {r['case_id']} | {r['description'][:50]} | "
                f"{turns_str[:60]} | {'PASS' if r['checks_passed'] else 'FAIL'} |\n"
            )
    print(f"Report: {json_path}")
    print(f"Report: {md_path}")


if __name__ == "__main__":
    asyncio.run(run())
