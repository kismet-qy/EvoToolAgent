"""Redis Session Persistence Eval — dialogue state survives across turns via Redis.

Usage:
  python scripts/run_redis_session_eval.py

Requires USE_REDIS_SESSION=true and a running Redis server.
Each turn calls handle_message with the same session_id. The session is
saved to Redis after each turn and reloaded from Redis at the start of
the next turn (via _get_or_create_session → store.get).

If USE_REDIS_SESSION is false, exits with a message and code 0
(this eval is optional and should not block CI).
"""

import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import datetime, timezone


async def run():
    from app.core.config import settings

    if not settings.USE_REDIS_SESSION:
        print("Redis session disabled. Skipping Redis session eval.")
        print("Set USE_REDIS_SESSION=true and ensure Redis is running to run this eval.")
        return

    from app.eval.session_cleanup import clear_eval_sessions
    n = await clear_eval_sessions()
    if n:
        print(f"Cleared Redis eval session keys: {n}")

    from app.agent.airline_runtime import AirlineCustomerServiceRuntime
    from app.storage.database import async_session, init_db
    from app.storage.seed import seed_database

    await init_db()
    async with async_session() as db:
        await seed_database(db, "success_active_refundable")

    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "v3_5", "redis_session_cases.json"
    )
    with open(cases_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    cases = data["cases"]

    print(f"Redis Session Eval: {len(cases)} cases")
    print(f"Redis backend: {settings.REDIS_URL}")
    print(f"Session TTL: {settings.SESSION_TTL_SECONDS}s")
    print(f"{'='*60}")

    runtime = AirlineCustomerServiceRuntime()
    results = []

    for case in cases:
        cid = case["case_id"]
        messages = case["messages"]
        expected = case.get("expected", {})
        session_id = f"redis_{cid}"

        # Fresh seed per case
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
                        "session_id": session_id,
                        "user_id": "user_001",
                        "_skip_auto_seed": i > 0,
                    },
                )
            except Exception as e:
                result = {"answer": f"error: {e}", "route": "error"}
                check_details.append(f"turn{i+1} exception: {e}")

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
        t2 = turn_results[1] if len(turn_results) >= 2 else {}
        t3 = turn_results[2] if len(turn_results) >= 3 else {}

        # ── Checks ──
        if expected.get("turn2_pending_action_not_null") is True:
            if not t2.get("pending_action"):
                checks_passed = False
                check_details.append("turn2 pending_action should not be null")
        if expected.get("turn2_tools_include"):
            for t in expected["turn2_tools_include"]:
                if t not in t2.get("tools_executed", []):
                    check_details.append(f"turn2 missing tool: {t}")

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
        for kw in (expected.get("answer_contains") or []):
            if kw not in last.get("answer_preview", ""):
                checks_passed = False
                check_details.append(f"answer missing keyword: {kw}")

        status = "PASS" if checks_passed else "FAIL"
        print(f"  [{status}] {cid}: {case['description'][:60]}")
        print(f"         turns: {' → '.join([t['route'] for t in turn_results])}")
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
        "dataset": "redis_session_v3_5",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "redis_backend": str(settings.REDIS_URL),
        "summary": {"total": total, "passed": passed, "failed": failed},
        "cases": results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v3_5")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "redis_session_eval_report.json")
    md_path = os.path.join(report_dir, "redis_session_eval_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Redis Session Eval V3.5 Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write(f"**Redis backend**: {report['redis_backend']}\n\n")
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
