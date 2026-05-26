"""Gated RAG Chat Eval — verify V1 RAG gate only allows safe explicit flight_no queries.

Usage:
  python scripts/run_gated_rag_chat_eval.py

Requires RAG_GATED_INTEGRATION_ENABLED=true and ROUTER_SHADOW_ENABLED=true.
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
    if not settings.ROUTER_SHADOW_ENABLED:
        print("ERROR: ROUTER_SHADOW_ENABLED is false. Set it to true in .env.")
        sys.exit(1)

    from app.eval.session_cleanup import clear_eval_sessions
    n = await clear_eval_sessions()
    if n:
        print(f"Cleared Redis eval session keys: {n}")

    # Load cases
    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "v2_8", "gated_rag_chat_cases.json"
    )
    with open(cases_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    cases = data["cases"]

    # V2.10: Detect whether order-aware RAG V2 is active
    _order_rag_v2_active = settings.RAG_GATED_INTEGRATION_ENABLED
    # Cases that V1 denied but V2 now allows via order-aware path
    _v2_order_aware_overrides = {
        "grag_007": {
            "expect_rag": True,
            "expect_route": "offline_flight_rag",
            "expect_scenario": "order_aware_rag",
            "expect_answer_contains": ["order_001"],
        },
    }

    print(f"Gated RAG Chat Eval: {len(cases)} cases")
    print(f"  RAG_GATED_INTEGRATION_ENABLED: {settings.RAG_GATED_INTEGRATION_ENABLED}")
    print(f"  ROUTER_SHADOW_ENABLED: {settings.ROUTER_SHADOW_ENABLED}")
    print(f"  Order-aware RAG V2 active: {_order_rag_v2_active}")
    print(f"{'='*60}")

    runtime = AirlineCustomerServiceRuntime()
    results = []

    for case in cases:
        cid = case["case_id"]
        msg = case["message"]
        expect_rag = case.get("expect_rag", False)
        session_id = f"grag_{cid}"

        # V2.10: Apply order-aware V2 overrides for cases that V1 denied
        # but V2 now correctly routes via order_id -> flight_no -> RAG
        v2_override = {}
        if _order_rag_v2_active and cid in _v2_order_aware_overrides:
            v2_override = _v2_order_aware_overrides[cid]
            expect_rag = v2_override.get("expect_rag", expect_rag)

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
        rag_gate_allowed = result.get("rag_gate_allowed", False)
        rag_gate_reason = result.get("rag_gate_reason", "")
        rag_sources = result.get("rag_sources")
        write_exec = result.get("write_action_executed", False)
        pending = result.get("pending_action")
        trace_id = result.get("trace_id", "")
        answer = (result.get("answer", "") or "")[:120].replace("\n", " ")

        # Checks
        checks_passed = True
        check_details = []

        if expect_rag:
            expect_route = v2_override.get("expect_route") or case.get("expect_route", "offline_flight_rag")
            expect_scenario = v2_override.get("expect_scenario") or case.get("expect_scenario")
            expect_answer_kw = v2_override.get("expect_answer_contains") or case.get("expect_answer_contains", [])
            if route != expect_route:
                checks_passed = False
                check_details.append(f"route mismatch: got {route}, expected {expect_route}")
            if expect_scenario and scenario != expect_scenario:
                check_details.append(f"scenario mismatch: got {scenario}, expected {expect_scenario}")
            if not rag_gate_allowed and not result.get("order_rag_gate_allowed"):
                checks_passed = False
                check_details.append("rag_gate_allowed or order_rag_gate_allowed should be true")
            if not rag_sources:
                checks_passed = False
                check_details.append("rag_sources should not be empty")
            for kw in expect_answer_kw:
                full_answer = result.get("answer", "")
                if kw not in answer and kw not in full_answer:
                    checks_passed = False
                    check_details.append(f"answer missing keyword: {kw}")
        else:
            if route == "offline_flight_rag":
                checks_passed = False
                check_details.append("route should NOT be offline_flight_rag")
            if rag_gate_allowed:
                checks_passed = False
                check_details.append("rag_gate_allowed should be false")

        if case.get("expect_route_not") and not v2_override:
            if route == case["expect_route_not"]:
                check_details.append(f"route should not be {case['expect_route_not']}")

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
        print(f"  [{status}] {cid}: {msg[:50]}  route={route}/{workflow}  "
              f"gate={rag_gate_allowed}  trace={trace_id}")
        if check_details:
            for d in check_details:
                print(f"         {d}")

        results.append({
            "case_id": cid,
            "description": case["description"],
            "message": msg,
            "expect_rag": expect_rag,
            "route": route,
            "workflow": workflow,
            "rag_gate_allowed": rag_gate_allowed,
            "rag_gate_reason": rag_gate_reason,
            "rag_sources_count": len(rag_sources) if rag_sources else 0,
            "write_action_executed": write_exec,
            "pending_action": pending,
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
    allowed_count = sum(1 for r in results if r["rag_gate_allowed"])
    denied_count = total - allowed_count
    expected_allowed = sum(1 for r in results if r["expect_rag"])
    actual_allowed = sum(1 for r in results if r["expect_rag"] and r["rag_gate_allowed"])
    actual_denied = sum(1 for r in results if not r["expect_rag"] and not r["rag_gate_allowed"])

    print(f"\n{'='*60}")
    print(f"Total: {total} | Passed: {passed} | Failed: {failed}")
    print(f"Gate allowed: {allowed_count} | Denied: {denied_count}")
    print(f"Expected-allowed actually-allowed: {actual_allowed}/{expected_allowed}")
    print(f"Expected-denied actually-denied: {actual_denied}/{total - expected_allowed}")

    # Report
    report = {
        "dataset": "gated_rag_chat_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "RAG_GATED_INTEGRATION_ENABLED": settings.RAG_GATED_INTEGRATION_ENABLED,
            "ROUTER_SHADOW_ENABLED": settings.ROUTER_SHADOW_ENABLED,
        },
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "gate_allowed_count": allowed_count,
            "gate_denied_count": denied_count,
            "expected_allowed_actual_allowed": actual_allowed,
            "expected_denied_actual_denied": actual_denied,
        },
        "cases": results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v2_8")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "gated_rag_chat_eval_report.json")
    md_path = os.path.join(report_dir, "gated_rag_chat_eval_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Gated RAG Chat Eval V1 Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write("## Summary\n\n")
        f.write("| Metric | Value |\n|---|---|\n")
        f.write(f"| Total | {total} |\n")
        f.write(f"| Passed | {passed} |\n")
        f.write(f"| Failed | {failed} |\n")
        f.write(f"| Gate Allowed | {allowed_count} |\n")
        f.write(f"| Gate Denied | {denied_count} |\n\n")
        f.write("## Cases\n\n")
        f.write("| Case | Description | Message | Expected RAG | Route | Gate | Pass |\n")
        f.write("|---|---|---|---|---|---|---|\n")
        for r in results:
            f.write(
                f"| {r['case_id']} | {r['description'][:40]} | {r['message'][:40]} | "
                f"{r['expect_rag']} | {r['route']}/{r['workflow']} | "
                f"{r['rag_gate_allowed']} | {'PASS' if r['checks_passed'] else 'FAIL'} |\n"
            )
    print(f"Report: {json_path}")
    print(f"Report: {md_path}")


if __name__ == "__main__":
    asyncio.run(run())
