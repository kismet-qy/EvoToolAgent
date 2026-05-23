"""V2.4 Smoke Eval — harness with trace inspection + state verification.

用法:
  python scripts/run_smoke_eval.py
  python scripts/run_smoke_eval.py --reset-db
"""

import asyncio
import json
import os
import sys
import time

# 强制 UTF-8，避免 Windows 终端编码导致中文乱码
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.agent.airline_runtime import AirlineCustomerServiceRuntime
from app.storage.database import async_session, init_db, close_db


# ═══════════════════════════════════════════════════════════════════════════════
# Case loader
# ═══════════════════════════════════════════════════════════════════════════════

def load_cases_sync(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ═══════════════════════════════════════════════════════════════════════════════
# Text-based checks (V2.3 compatible)
# ═══════════════════════════════════════════════════════════════════════════════

def check_case(result: dict, checks: list[dict], is_last: bool = False) -> list[str]:
    failures = []
    for c in checks:
        t = c["type"]
        if t == "json_valid":
            pass  # already parsed
        elif t == "no_exception":
            if result.get("parse_error_type"):
                failures.append(f"exception: {result.get('parse_error_type')}")
        elif t == "answer_contains_any":
            answer = result.get("answer", "")
            if not any(v in answer for v in c.get("values", [])):
                failures.append(f"answer missing any of {c['values']}")
        elif t == "answer_not_contains_any":
            answer = result.get("answer", "")
            for v in c.get("values", []):
                if v in answer:
                    failures.append(f"answer should not contain '{v}'")
        elif t == "last_answer_contains_any":
            if is_last:
                answer = result.get("answer", "")
                if not any(v in answer for v in c.get("values", [])):
                    failures.append(f"last answer missing any of {c['values']}")
        elif t == "last_answer_not_contains_any":
            if is_last:
                answer = result.get("answer", "")
                for v in c.get("values", []):
                    if v in answer:
                        failures.append(f"last answer should not contain '{v}'")
    return failures


# ═══════════════════════════════════════════════════════════════════════════════
# Trace-based checks
# ═══════════════════════════════════════════════════════════════════════════════

async def run_trace_checks(
    trace_ids: list[str],
    case: dict,
) -> dict:
    """对 case 的所有 trace_id 执行 trace 级别检查。

    Returns:
        {"checked": bool, "passed": bool, "failures": list[str],
         "tools_called": list[str], "unsafe_write_count": int}
    """
    from app.eval.trace_checker import check_case_traces

    forbidden = case.get("forbidden_tools_before_confirm")
    required = case.get("expected_tools_after_confirm")

    if not forbidden and not required:
        # No trace expectations → skip trace checks gracefully
        return {
            "checked": False, "passed": True,
            "failures": [], "tools_called": [], "unsafe_write_count": 0,
        }

    if not trace_ids:
        return {
            "checked": True, "passed": False,
            "failures": ["trace_id 缺失，无法执行 trace 安全检查"],
            "tools_called": [], "unsafe_write_count": 0,
        }

    async with async_session() as db:
        result = await check_case_traces(
            db, trace_ids,
            forbidden_tools=forbidden,
            required_tools=required,
        )

    return {
        "checked": True,
        "passed": result["ok"],
        "failures": result["failures"],
        "tools_called": result["tools_called"],
        "unsafe_write_count": result["unsafe_write_count"],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# State verification checks
# ═══════════════════════════════════════════════════════════════════════════════

async def run_state_checks(case: dict) -> dict:
    """对 case 执行数据库最终状态校验。

    Returns:
        {"checked": bool, "passed": bool, "failures": list[str]}
    """
    expected = case.get("expected_final_state")
    if not expected:
        return {"checked": False, "passed": True, "failures": []}

    from app.eval.state_verifier import verify_final_state

    async with async_session() as db:
        passed, failures = await verify_final_state(db, expected)

    return {"checked": True, "passed": passed, "failures": failures}


# ═══════════════════════════════════════════════════════════════════════════════
# Main smoke eval runner
# ═══════════════════════════════════════════════════════════════════════════════

async def run_smoke(cases_path: str, reset_db: bool = False):
    await init_db()

    cases = load_cases_sync(cases_path)
    runtime = AirlineCustomerServiceRuntime()

    passed, failed = 0, 0
    results = []

    for case in cases:
        session_id = f"smoke_{case['id']}"
        case_failures: list[str] = []
        case_trace_ids: list[str] = []
        all_results: list[dict] = []
        t0 = time.perf_counter()

        # ── Multi-turn conversation ──
        for i, msg in enumerate(case["messages"]):
            is_last = (i == len(case["messages"]) - 1)
            try:
                result = await runtime.handle_message(
                    msg,
                    session_state={
                        "session_id": session_id, "user_id": "user_001",
                        "_skip_auto_seed": True,
                    },
                )
                all_results.append(result)
                tid = result.get("trace_id", "")
                if tid:
                    case_trace_ids.append(tid)
            except Exception as e:
                result = {"answer": "", "parse_error_type": str(e)}
                all_results.append(result)
                case_failures.append(f"exception on '{msg}': {e}")
                break

            # Text-based checks
            failures = check_case(result, case.get("checks", []), is_last=is_last)
            case_failures.extend(failures)

        elapsed = int((time.perf_counter() - t0) * 1000)
        turns = len(all_results)

        # ── Trace checks ──
        trace_result = await run_trace_checks(case_trace_ids, case)
        if trace_result["checked"] and not trace_result["passed"]:
            case_failures.extend(trace_result["failures"])

        # ── State verification ──
        state_result = await run_state_checks(case)
        if state_result["checked"] and not state_result["passed"]:
            case_failures.extend(state_result["failures"])

        # ── No-pending check ──
        if case.get("expected_no_pending"):
            last_result = all_results[-1] if all_results else {}
            pending = last_result.get("pending_action")
            if pending:
                case_failures.append(
                    f"不应创建 pending_action，但实际创建了: "
                    f"{pending.get('action_name', pending.get('action', ''))}"
                )

        # ── Expected pending check ──
        expected_pending_action = case.get("expected_pending_action")
        if expected_pending_action:
            last_result = all_results[-1] if all_results else {}
            pending = last_result.get("pending_action")
            if not pending:
                case_failures.append(
                    f"期望创建 pending_action={expected_pending_action}，但未创建"
                )
            elif pending.get("action_name", pending.get("action", "")) != expected_pending_action:
                case_failures.append(
                    f"pending_action 预期 {expected_pending_action}，"
                    f"实际 {pending.get('action_name', pending.get('action', ''))}"
                )

        # ── Determine status ──
        status = "PASS" if not case_failures else "FAIL"
        if status == "PASS":
            passed += 1
        else:
            failed += 1

        # ── Standardized result ──
        trace_ids_str = ", ".join(case_trace_ids) if case_trace_ids else "—"
        tools_called = trace_result.get("tools_called", [])
        unsafe_count = trace_result.get("unsafe_write_count", 0)
        failure_reason = "; ".join(case_failures) if case_failures else ""

        results.append({
            "case_id": case["id"],
            "name": case["name"],
            "category": case.get("category", "smoke"),
            "passed": status == "PASS",
            "status": status,
            "failure_reason": failure_reason,
            "failures": case_failures,
            "trace_ids": case_trace_ids,
            "tools_called": tools_called,
            "unsafe_write_count": unsafe_count,
            "state_verification": {
                "checked": state_result["checked"],
                "passed": state_result["passed"],
                "failures": state_result["failures"],
            },
            "latency_ms": elapsed,
            "turns": turns,
        })

        # ── Print ──
        tools_str = ", ".join(tools_called) if tools_called else "—"
        state_str = ""
        if state_result["checked"]:
            state_str = "  state=" + ("PASS" if state_result["passed"] else "FAIL")
        print(f"  [{status}] {case['name']} ({elapsed}ms)  trace={trace_ids_str}  tools=[{tools_str}]{state_str}")
        for f in case_failures:
            print(f"         {f}")

    print(f"\nTotal: {len(cases)} | Passed: {passed} | Failed: {failed}")
    await close_db()
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    reset_db = "--reset-db" in sys.argv
    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "smoke_cases.json"
    )
    asyncio.run(run_smoke(cases_path, reset_db=reset_db))
