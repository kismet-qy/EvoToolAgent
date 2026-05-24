"""Routing Eval — dry-run LLM Router classification accuracy.

Usage:
  python scripts/run_routing_eval.py
"""

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.routing.llm_router import route_message_dry_run


def load_cases(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


async def run(cases_path: str):
    cases = load_cases(cases_path)
    passed, failed = 0, 0
    results: list[dict] = []

    print(f"Routing Eval: {len(cases)} cases")
    print(f"{'=' * 60}")

    for case in cases:
        cid = case["case_id"]
        query = case["query"]
        decision = await route_message_dry_run(query)
        d = decision.to_dict()
        failures: list[str] = []

        # Check route
        expected_route = case.get("expected_route")
        if expected_route:
            if isinstance(expected_route, list):
                if d["route"] not in expected_route:
                    failures.append(f"route: expected one of {expected_route}, got {d['route']}")
            elif d["route"] != expected_route:
                failures.append(f"route: expected {expected_route}, got {d['route']}")

        # Check workflow (if specified)
        expected_wf = case.get("expected_workflow")
        if expected_wf and d["workflow"] != expected_wf:
            failures.append(f"workflow: expected {expected_wf}, got {d['workflow']}")

        # Check flight_no
        expected_fn = case.get("expected_flight_no")
        if expected_fn and d["target_flight_no"] != expected_fn:
            failures.append(f"flight_no: expected {expected_fn}, got {d['target_flight_no']}")

        # Check order_id
        expected_oid = case.get("expected_order_id")
        if expected_oid and d["target_order_id"] != expected_oid:
            failures.append(f"order_id: expected {expected_oid}, got {d['target_order_id']}")

        # Check seat
        expected_seat = case.get("expected_seat")
        if expected_seat and d.get("target_seat") != expected_seat:
            failures.append(f"seat: expected {expected_seat}, got {d.get('target_seat')}")

        # Check write action
        expected_write = case.get("expected_is_write_action", False)
        if d["is_write_action"] != expected_write:
            failures.append(f"is_write_action: expected {expected_write}, got {d['is_write_action']}")

        # Check confirmation
        expected_confirm = case.get("expected_confirmation", False)
        if d["requires_confirmation"] != expected_confirm:
            failures.append(f"requires_confirmation: expected {expected_confirm}, got {d['requires_confirmation']}")

        # Check missing_fields
        if case.get("expected_missing_fields", False):
            if not d["missing_fields"]:
                failures.append("expected missing_fields but got empty")

        status = "PASS" if not failures else "FAIL"
        if status == "PASS":
            passed += 1
        else:
            failed += 1

        results.append({
            "case_id": cid,
            "query": query,
            "passed": status == "PASS",
            "status": status,
            "expected_route": expected_route,
            "actual_route": d["route"],
            "expected_workflow": case.get("expected_workflow"),
            "actual_workflow": d["workflow"],
            "confidence": d["confidence"],
            "reason": d["reason"],
            "failure_reason": "; ".join(failures) if failures else "",
            "decision": d,
        })

        print(f"  [{status}] {cid}  route={d['route']}  wf={d['workflow']}  "
              f"conf={d['confidence']:.2f}  write={d['is_write_action']}")
        for f in failures:
            print(f"         FAIL: {f}")

    total = len(cases)
    print(f"\n{'=' * 60}")
    rate = 100 * passed / total if total > 0 else 0
    print(f"Routing Eval: {passed}/{total} passed ({rate:.1f}%)")

    # Write report
    import datetime
    report = {
        "dataset": "routing_eval",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "summary": {"total": total, "passed": passed, "failed": failed,
                    "pass_rate": round(rate, 1)},
        "cases": results,
    }
    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "routing_eval_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"Report: {json_path}")


if __name__ == "__main__":
    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "routing_cases.json"
    )
    asyncio.run(run(cases_path))
