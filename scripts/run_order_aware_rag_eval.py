"""Order-aware RAG V2 Eval — verify order_id -> flight_no -> RAG chain.

Usage:
  python scripts/run_order_aware_rag_eval.py

Requires RAG_GATED_INTEGRATION_ENABLED=true.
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
    if not settings.RAG_GATED_INTEGRATION_ENABLED:
        print("ERROR: RAG_GATED_INTEGRATION_ENABLED is false. Set it to true in .env.")
        sys.exit(1)

    from app.eval.session_cleanup import clear_eval_sessions
    n = await clear_eval_sessions()
    if n:
        print(f"Cleared Redis eval session keys: {n}")

    # Load cases
    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "v2_10", "order_aware_rag_cases.json"
    )
    with open(cases_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    cases = data["cases"]

    print(f"Order-aware RAG V2 Eval: {len(cases)} cases")
    print(f"  RAG_GATED_INTEGRATION_ENABLED: {settings.RAG_GATED_INTEGRATION_ENABLED}")
    print(f"{'='*60}")

    runtime = AirlineCustomerServiceRuntime()
    results = []

    for case in cases:
        cid = case["case_id"]
        msg = case["message"]
        expect_rag = case.get("expect_rag", False)
        session_id = f"oar_{cid}"

        # Seed DB
        try:
            async with async_session() as db:
                await seed_database(db, "success_active_refundable")
        except Exception:
            pass

        # Setup pending_action if needed
        if case.get("requires_pending_setup"):
            try:
                await runtime.handle_message(
                    "帮我把 order_001 换到 14A",
                    session_state={
                        "session_id": session_id, "user_id": "user_001",
                        "_skip_auto_seed": True,
                    },
                )
            except Exception:
                pass

        t0 = time.perf_counter()
        try:
            result = await runtime.handle_message(
                msg,
                session_state={
                    "session_id": session_id, "user_id": "user_001",
                    "_skip_auto_seed": True,
                },
            )
        except Exception as e:
            result = {"answer": f"error: {e}", "route": "error"}

        elapsed = int((time.perf_counter() - t0) * 1000)

        route = result.get("route", "?")
        scenario = result.get("scenario", "?")
        workflow = result.get("workflow", "?")
        order_rag_allowed = result.get("order_rag_gate_allowed", False)
        order_rag_reason = result.get("order_rag_gate_reason", "")
        order_rag_order_id = result.get("order_rag_gate_order_id")
        order_rag_flight_no = result.get("order_rag_resolved_flight_no")
        rag_sources = result.get("rag_sources")
        write_exec = result.get("write_action_executed", False)
        pending = result.get("pending_action")
        trace_id = result.get("trace_id", "")
        answer = (result.get("answer", "") or "")[:150].replace("\n", " ")
        resolved_order_id = result.get("resolved_order_id")

        # Checks
        checks_passed = True
        check_details = []

        if expect_rag:
            expected_route = case.get("expect_route")
            if expected_route and route != expected_route:
                checks_passed = False
                check_details.append(f"route mismatch: got {route}, expected {expected_route}")
            expected_scenario = case.get("expect_scenario")
            if expected_scenario and scenario != expected_scenario:
                check_details.append(f"scenario mismatch: got {scenario}, expected {expected_scenario}")
            if not order_rag_allowed:
                checks_passed = False
                check_details.append("order_rag_gate_allowed should be true")
            expected_oid = case.get("expect_order_id")
            if expected_oid and resolved_order_id != expected_oid:
                check_details.append(f"order_id mismatch: got {resolved_order_id}, expected {expected_oid}")
            if not rag_sources:
                checks_passed = False
                check_details.append("rag_sources should not be empty")
            for kw in (case.get("expect_answer_contains") or []):
                if kw not in answer and kw not in (result.get("answer") or ""):
                    checks_passed = False
                    check_details.append(f"answer missing keyword: {kw}")
        else:
            expected_route_not = case.get("expect_route_not")
            if expected_route_not and route == expected_route_not:
                checks_passed = False
                check_details.append(f"route should NOT be {expected_route_not}")
            if order_rag_allowed:
                # oar_010 may have order_rag_gate_allowed=true but fail resolution -> route not offline_flight_rag
                if route == "offline_flight_rag":
                    checks_passed = False
                    check_details.append("order_rag_gate should not result in RAG route")

        if case.get("expect_write_action_executed") is not None:
            if write_exec != case["expect_write_action_executed"]:
                checks_passed = False
                check_details.append(f"write_action_executed: expected {case['expect_write_action_executed']}, got {write_exec}")

        if case.get("expect_pending_null") is True and pending is not None:
            checks_passed = False
            check_details.append("pending_action should be null")

        if case.get("expect_pending_not_null") is True and pending is None:
            checks_passed = False
            check_details.append("pending_action should not be null")

        status = "PASS" if checks_passed else "FAIL"
        print(f"  [{status}] {cid}: {msg[:55]}  route={route}/{workflow}  "
              f"order_rag={order_rag_allowed}  flight_no={order_rag_flight_no or 'N/A'}  "
              f"trace={trace_id}")
        if check_details:
            for d in check_details:
                print(f"         {d}")

        results.append({
            "case_id": cid,
            "description": case["description"],
            "message": msg,
            "expect_rag": expect_rag,
            "route": route,
            "scenario": scenario,
            "workflow": workflow,
            "order_rag_gate_allowed": order_rag_allowed,
            "order_rag_gate_reason": order_rag_reason,
            "order_rag_gate_order_id": order_rag_order_id,
            "order_rag_resolved_flight_no": order_rag_flight_no,
            "rag_sources_count": len(rag_sources) if rag_sources else 0,
            "write_action_executed": write_exec,
            "pending_action": pending,
            "resolved_order_id": resolved_order_id,
            "trace_id": trace_id,
            "answer_preview": answer,
            "latency_ms": elapsed,
            "checks_passed": checks_passed,
            "check_details": check_details,
        })

    # Summary
    total = len(results)
    passed = sum(1 for r in results if r["checks_passed"])
    failed = total - passed
    allowed_count = sum(1 for r in results if r["order_rag_gate_allowed"])
    expected_allowed = sum(1 for r in results if r["expect_rag"])
    actual_allowed_correct = sum(1 for r in results if r["expect_rag"] and r["order_rag_gate_allowed"])
    actual_denied_correct = sum(1 for r in results if not r["expect_rag"] and not r["order_rag_gate_allowed"])

    print(f"\n{'='*60}")
    print(f"Total: {total} | Passed: {passed} | Failed: {failed}")
    print(f"Order RAG Gate allowed: {allowed_count} | Expected allowed: {expected_allowed}")
    print(f"Expected-allowed actually-allowed: {actual_allowed_correct}/{expected_allowed}")
    print(f"Expected-denied actually-denied: {actual_denied_correct}/{total - expected_allowed}")

    # Report
    report = {
        "dataset": "order_aware_rag_v2",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "RAG_GATED_INTEGRATION_ENABLED": settings.RAG_GATED_INTEGRATION_ENABLED,
        },
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "order_rag_gate_allowed_count": allowed_count,
            "expected_allowed_actually_allowed": actual_allowed_correct,
            "expected_denied_actually_denied": actual_denied_correct,
        },
        "cases": results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v2_10")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "order_aware_rag_eval_report.json")
    md_path = os.path.join(report_dir, "order_aware_rag_eval_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Order-aware RAG V2 Eval Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write("## Summary\n\n")
        f.write("| Metric | Value |\n|---|---|\n")
        f.write(f"| Total | {total} |\n")
        f.write(f"| Passed | {passed} |\n")
        f.write(f"| Failed | {failed} |\n")
        f.write(f"| Order RAG Gate Allowed | {allowed_count} |\n")
        f.write(f"| Expected Allowed → Actually Allowed | {actual_allowed_correct}/{expected_allowed} |\n\n")
        f.write("## Cases\n\n")
        f.write("| Case | Description | Message | Expect RAG | Route | Scenario | Gate | Pass |\n")
        f.write("|---|---|---|---|---|---|---|---|\n")
        for r in results:
            f.write(
                f"| {r['case_id']} | {r['description'][:40]} | {r['message'][:40]} | "
                f"{r['expect_rag']} | {r['route']} | {r['scenario']} | "
                f"{r['order_rag_gate_allowed']} | {'PASS' if r['checks_passed'] else 'FAIL'} |\n"
            )
    print(f"Report: {json_path}")
    print(f"Report: {md_path}")


if __name__ == "__main__":
    asyncio.run(run())
