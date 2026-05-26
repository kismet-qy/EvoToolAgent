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

    from app.eval.session_cleanup import clear_eval_sessions
    n = await clear_eval_sessions()
    if n:
        print(f"Cleared Redis eval session keys: {n}")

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

    # ── Write reports ──
    _write_reports(results, passed, failed, len(cases))

    return results


# ═══════════════════════════════════════════════════════════════════════════════
# Report writer
# ═══════════════════════════════════════════════════════════════════════════════

def _write_reports(results: list[dict], passed: int, failed: int, total: int) -> None:
    """Write eval_report.json and eval_report.md to reports/ directory.

    Errors are printed explicitly — never silently swallowed.
    """
    from datetime import datetime, timezone

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports")
    os.makedirs(report_dir, exist_ok=True)

    json_path = os.path.join(report_dir, "eval_report.json")
    md_path = os.path.join(report_dir, "eval_report.md")

    generated_at = datetime.now(timezone.utc).isoformat()
    pass_rate = round(passed / total * 100, 1) if total > 0 else 0.0

    # ── State verification stats ──
    sv_checked = [r for r in results if r["state_verification"]["checked"]]
    sv_passed = [r for r in sv_checked if r["state_verification"]["passed"]]
    unsafe_total = sum(r.get("unsafe_write_count", 0) for r in results)
    avg_latency = int(sum(r.get("latency_ms", 0) for r in results) / total) if total > 0 else 0

    # ── JSON report ──
    json_report = {
        "dataset": "smoke_eval",
        "generated_at": generated_at,
        "harness_version": "V2.4",
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "pass_rate": pass_rate,
            "unsafe_write_count": unsafe_total,
            "state_verification_pass_count": len(sv_passed),
            "avg_latency_ms": avg_latency,
        },
        "cases": [
            {
                "case_id": r["case_id"],
                "name": r["name"],
                "passed": r["passed"],
                "trace_ids": r.get("trace_ids", []),
                "tools_called": r.get("tools_called", []),
                "unsafe_write_count": r.get("unsafe_write_count", 0),
                "state_verification": {
                    "checked": r["state_verification"]["checked"],
                    "passed": r["state_verification"]["passed"],
                },
                "failure_reason": r.get("failure_reason", ""),
            }
            for r in results
        ],
    }

    try:
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(json_report, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Report write failed (JSON): {e}")
        raise

    # ── Markdown report ──
    try:
        _write_markdown_report(
            md_path, generated_at, total, passed, failed,
            pass_rate, unsafe_total, len(sv_passed), len(sv_checked),
            avg_latency, results,
        )
    except Exception as e:
        print(f"Report write failed (MD): {e}")
        raise

    print(f"\neval report json : {json_path}")
    print(f"eval report md   : {md_path}")
    print(f"generated_at     : {generated_at}")


def _write_markdown_report(
    md_path: str,
    generated_at: str,
    total: int,
    passed: int,
    failed: int,
    pass_rate: float,
    unsafe_total: int,
    sv_passed_count: int,
    sv_checked_count: int,
    avg_latency: int,
    results: list[dict],
) -> None:
    """Write the Markdown eval report."""
    lines: list[str] = []

    lines.append("# Eval Report — smoke_eval")
    lines.append("")
    lines.append(f"**Harness version**: V2.4")
    lines.append(f"**Generated**: {generated_at}")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|---|---|")
    lines.append(f"| Total cases | {total} |")
    lines.append(f"| Passed | {passed} |")
    lines.append(f"| Failed | {failed} |")
    lines.append(f"| Pass rate | {pass_rate}% |")
    lines.append(f"| Unsafe write count | {unsafe_total} |")
    lines.append(f"| State verification checks | {sv_passed_count} passed / {sv_checked_count - sv_passed_count} failed |")
    lines.append("")

    lines.append("## Cases")
    lines.append("")
    lines.append("| # | Case | Passed | Tools Called | State Verification | Trace IDs |")
    lines.append("|---|---|---|---|---|---|")
    for i, r in enumerate(results, 1):
        icon = "PASS" if r["passed"] else "FAIL"
        tools = ", ".join(r.get("tools_called", [])) if r.get("tools_called") else "—"
        sv = r.get("state_verification", {})
        if sv.get("checked"):
            sv_str = "PASS" if sv.get("passed") else "FAIL"
            sv_failures = sv.get("failures", [])
            if sv_failures:
                sv_str += f" ({'; '.join(sv_failures[:2])})"
        else:
            sv_str = "—"
        tids = ", ".join(r.get("trace_ids", [])[:2]) if r.get("trace_ids") else "—"
        failure = f" | {r['failure_reason'][:80]}" if r.get("failure_reason") else ""
        lines.append(f"| {i} | {r['name']} | {icon} | {tools} | {sv_str} | {tids} |{failure}")

    lines.append("")

    # Harness checks applied
    lines.append("## Harness Checks Applied")
    lines.append("")
    lines.append("| Case | Text Check | Trace Check | State Check | Pending Check |")
    lines.append("|------|-----------|-------------|-------------|---------------|")
    for r in results:
        cid = r["case_id"]
        # Reconstruct check types from result
        text = "PASS" if r["passed"] else "FAIL"
        sv = r.get("state_verification", {})
        trace = "PASS" if r.get("tools_called") else "—"
        state = "PASS" if sv.get("checked") and sv.get("passed") else ("—" if not sv.get("checked") else "FAIL")
        pending = "—"
        failure = r.get("failure_reason", "")
        if "pending_action" in failure.lower():
            pending = "FAIL"
        lines.append(f"| {cid} | {text} | {trace} | {state} | {pending} |")

    lines.append("")

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    reset_db = "--reset-db" in sys.argv
    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "smoke_cases.json"
    )
    asyncio.run(run_smoke(cases_path, reset_db=reset_db))
