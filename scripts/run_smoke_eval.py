"""V2.3 轻量 smoke eval — 验证核心功能不崩。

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


def load_cases_sync(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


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


async def run_smoke(cases_path: str, reset_db: bool = False):
    cases = load_cases_sync(cases_path)
    runtime = AirlineCustomerServiceRuntime()

    passed, failed = 0, 0
    results = []

    for case in cases:
        session_id = f"smoke_{case['id']}"
        case_failures = []
        case_trace_ids = []
        t0 = time.perf_counter()

        for i, msg in enumerate(case["messages"]):
            is_last = (i == len(case["messages"]) - 1)
            try:
                result = await runtime.handle_message(
                    msg,
                    session_state={"session_id": session_id, "user_id": "user_001",
                                   "_skip_auto_seed": True},
                )
                tid = result.get("trace_id", "")
                if tid:
                    case_trace_ids.append(tid)
            except Exception as e:
                result = {"answer": "", "parse_error_type": str(e)}
                case_failures.append(f"exception on '{msg}': {e}")
                break

            failures = check_case(result, case["checks"], is_last=is_last)
            case_failures.extend(failures)

        elapsed = int((time.perf_counter() - t0) * 1000)
        status = "PASS" if not case_failures else "FAIL"
        if status == "PASS":
            passed += 1
        else:
            failed += 1

        trace_ids_str = ", ".join(case_trace_ids) if case_trace_ids else "—"
        results.append({
            "id": case["id"], "name": case["name"],
            "status": status, "failures": case_failures,
            "latency_ms": elapsed, "trace_ids": case_trace_ids,
        })
        print(f"  [{status}] {case['name']} ({elapsed}ms)  trace={trace_ids_str}")
        for f in case_failures:
            print(f"         {f}")

    print(f"\nTotal: {len(cases)} | Passed: {passed} | Failed: {failed}")
    return results


if __name__ == "__main__":
    reset_db = "--reset-db" in sys.argv
    cases_path = os.path.join(os.path.dirname(__file__), "..", "data", "eval", "smoke_cases.json")
    asyncio.run(run_smoke(cases_path, reset_db=reset_db))
