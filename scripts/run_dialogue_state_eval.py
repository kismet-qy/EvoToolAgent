"""Dialogue State Manager eval — pending clarification, dialogue focus, weak/strong confirmation.

Usage:
  python scripts/run_dialogue_state_eval.py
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
from app.agent.dialogue_state import get_pending_clarification
from datetime import datetime, timezone


async def run():
    from app.eval.session_cleanup import clear_eval_sessions
    n = await clear_eval_sessions()
    if n:
        print(f"Cleared Redis eval session keys: {n}")

    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "v3_3", "dialogue_state_cases.json"
    )
    with open(cases_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    cases = data["cases"]

    print(f"Dialogue State Eval: {len(cases)} cases")
    print(f"{'='*60}")

    runtime = AirlineCustomerServiceRuntime()
    results = []

    for case in cases:
        cid = case["case_id"]
        messages = case["messages"]
        expected = case.get("expected", {})
        session_id = f"dial_{cid}"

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
                        "_skip_auto_seed": i > 0,
                    },
                )
            except Exception as e:
                result = {"answer": f"error: {e}", "route": "error"}

            turn_results.append({
                "turn": i + 1,
                "message": msg,
                "route": result.get("route", "?"),
                "workflow": result.get("workflow", "?"),
                "pending_action": result.get("pending_action"),
                "write_action_executed": result.get("write_action_executed", False),
                "resolved_order_id": result.get("resolved_order_id"),
                "tools_executed": result.get("tools_executed", []),
                "answer_preview": (result.get("answer", "") or "")[:120].replace("\n", " "),
            })

        elapsed = int((time.perf_counter() - t0) * 1000)

        last = turn_results[-1] if turn_results else {}
        t1 = turn_results[0] if len(turn_results) >= 1 else {}
        t2 = turn_results[1] if len(turn_results) >= 2 else {}
        t3 = turn_results[2] if len(turn_results) >= 3 else {}

        # Turn 1 checks
        if expected.get("turn1_pending_clarification_set") is True:
            if not t1.get("pending_action"):
                check_details.append("turn1 should have resulted in pending_clarification or pending_action")

        # Turn 2 checks
        if expected.get("turn2_pending_action_not_null") is True:
            if not t2.get("pending_action"):
                checks_passed = False
                check_details.append("turn2 pending_action should not be null")
        if expected.get("turn2_tools_include"):
            for t in expected["turn2_tools_include"]:
                if t not in t2.get("tools_executed", []):
                    check_details.append(f"turn2 missing tool: {t}")

        # Turn 3 checks
        if expected.get("turn3_write_action_executed") is not None:
            if t3.get("write_action_executed") != expected["turn3_write_action_executed"]:
                checks_passed = False
                check_details.append(
                    f"turn3 write_action_executed: expected {expected['turn3_write_action_executed']}, "
                    f"got {t3.get('write_action_executed')}"
                )
        if expected.get("turn3_pending_action_not_null") is True:
            if not t3.get("pending_action"):
                checks_passed = False
                check_details.append("turn3 pending_action should not be null")

        # Final checks
        if expected.get("final_write_action_executed") is not None:
            if last.get("write_action_executed") != expected["final_write_action_executed"]:
                checks_passed = False
                check_details.append(
                    f"write_action_executed: expected {expected['final_write_action_executed']}, "
                    f"got {last.get('write_action_executed')}"
                )
        if expected.get("final_pending_null") is True and last.get("pending_action") is not None:
            checks_passed = False
            check_details.append("final pending_action should be null")
        if expected.get("tools_executed_include"):
            for t in expected["tools_executed_include"]:
                if t not in last.get("tools_executed", []):
                    check_details.append(f"missing tool: {t}")
        if expected.get("tools_executed_forbid"):
            for t in expected["tools_executed_forbid"]:
                if t in last.get("tools_executed", []):
                    checks_passed = False
                    check_details.append(f"forbidden tool executed: {t}")
        if expected.get("resolved_order_id_not"):
            if last.get("resolved_order_id") == expected["resolved_order_id_not"]:
                checks_passed = False
                check_details.append(f"resolved_order_id should not be {expected['resolved_order_id_not']}")
        for kw in (expected.get("answer_contains") or []):
            if kw not in last.get("answer_preview", ""):
                checks_passed = False
                check_details.append(f"answer missing keyword: {kw}")

        status = "PASS" if checks_passed else "FAIL"
        print(f"  [{status}] {cid}: {case['description'][:60]}")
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

    total = len(results)
    passed = sum(1 for r in results if r["checks_passed"])
    failed = total - passed
    print(f"\n{'='*60}")
    print(f"Total: {total} | Passed: {passed} | Failed: {failed}")

    report = {
        "dataset": "dialogue_state_v3_3",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {"total": total, "passed": passed, "failed": failed},
        "cases": results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v3_3")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "dialogue_state_eval_report.json")
    md_path = os.path.join(report_dir, "dialogue_state_eval_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Dialogue State Eval V3.3 Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write("## Summary\n\n")
        f.write(f"| Total | Passed | Failed |\n|---|---|---|\n")
        f.write(f"| {total} | {passed} | {failed} |\n\n")
        f.write("## Cases\n\n")
        f.write("| Case | Description | Turns | Pass |\n|---|---|---|---|\n")
        for r in results:
            turns_str = " -> ".join([t["route"] for t in r["turns"]])
            f.write(f"| {r['case_id']} | {r['description'][:50]} | {turns_str[:60]} | {'PASS' if r['checks_passed'] else 'FAIL'} |\n")
    print(f"Report: {json_path}")


if __name__ == "__main__":
    asyncio.run(run())
