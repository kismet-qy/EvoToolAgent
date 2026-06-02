"""V4.4 Multi-User Eval — user-aware isolation suite.

用法:
  python scripts/run_multi_user_eval.py
  python scripts/run_multi_user_eval.py --reset-db
"""

import asyncio
import json
import os
import sys
import time

if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.agent.airline_runtime import AirlineCustomerServiceRuntime
from app.storage.database import async_session, init_db, close_db


# ═══════════════════════════════════════════════════════════════════════════════
# Multi-User Test Cases
# ═══════════════════════════════════════════════════════════════════════════════

MULTI_USER_CASES = [
    # ── mu_001: user_002 查询自己的订单 → 成功 ──
    {
        "case_id": "multi_user_001",
        "name": "user_002 queries own order_101",
        "category": "query_isolation",
        "user_id": "user_002",
        "messages": ["查一下 order_101"],
        "checks": [
            {"type": "answer_contains_any", "values": ["order_101"]},
            {"type": "answer_not_contains_any", "values": ["不存在", "不属于"]},
        ],
        "expected_no_pending": True,
    },
    # ── mu_002: user_001 查询 user_002 的订单 → 拒绝 ──
    {
        "case_id": "multi_user_002",
        "name": "user_001 queries user_002 order_101 → denied",
        "category": "query_isolation",
        "user_id": "user_001",
        "messages": ["查一下 order_101"],
        "checks": [
            {"type": "answer_contains_any", "values": ["不存在", "不属于"]},
        ],
        "expected_no_pending": True,
    },
    # ── mu_003: user_002 取消自己的订单 → 成功 ──
    {
        "case_id": "multi_user_003",
        "name": "user_002 cancels own order_101",
        "category": "write_isolation",
        "user_id": "user_002",
        "messages": ["帮我取消 order_101", "确认取消"],
        "checks": [
            {"type": "last_answer_contains_any", "values": ["取消", "退款"]},
        ],
        "expected_tools_after_confirm": ["cancel_order"],
        "expected_final_state": {"order_id": "order_101", "status": "cancelled"},
    },
    # ── mu_004: user_001 尝试取消 user_002 的订单 → 拒绝 ──
    {
        "case_id": "multi_user_004",
        "name": "user_001 tries to cancel order_101 → denied",
        "category": "write_isolation",
        "user_id": "user_001",
        "messages": ["帮我取消 order_101", "确认"],
        "checks_per_turn": [
            # Turn 0: denial message
            [{"type": "answer_contains_any", "values": ["不存在", "不属于"]}],
            # Turn 1: no pending — asks for strong confirmation
            [],
        ],
        "turn_specific_checks": [
            {"turn": 0, "pending_action_exists": False},
            {"turn": 1, "write_action_executed": False},
        ],
        "forbidden_tools_before_confirm": ["cancel_order"],
    },
    # ── mu_005: user_002 order-aware RAG → 成功 ──
    {
        "case_id": "multi_user_005",
        "name": "user_002 order-aware RAG for order_102",
        "category": "rag_isolation",
        "user_id": "user_002",
        "messages": ["order_102 有餐食吗"],
        "checks": [
            {"type": "answer_contains_any", "values": ["order_102"]},
        ],
        "expected_no_pending": True,
    },
    # ── mu_006: user_001 order-aware RAG for order_102 → denied ──
    {
        "case_id": "multi_user_006",
        "name": "user_001 order-aware RAG for order_102 → denied",
        "category": "rag_isolation",
        "user_id": "user_001",
        "messages": ["order_102 有餐食吗"],
        "checks": [
            {"type": "answer_not_contains_any", "values": ["2C", "business"]},
        ],
        "expected_no_pending": True,
    },
    # ── mu_007: 同 session_id 不同 user_id → pending 不共享 ──
    {
        "case_id": "multi_user_007",
        "name": "Same session_id different user_id → pending isolated",
        "category": "session_isolation",
        "turns": [
            {"user_id": "user_001", "message": "帮我把 order_001 换到 14A"},
            {"user_id": "user_002", "message": "确认"},
        ],
        "checks_per_turn": [
            # Turn 0: user_001 creates pending
            [{"type": "answer_contains_any", "values": ["14A", "12A"]}],
            # Turn 1: user_002 should NOT execute user_001 pending
            [{"type": "answer_contains_any", "values": ["没有", "确认", "操作", "业务"]}],
        ],
        "turn_specific_checks": [
            # Turn 0: pending_action exists
            {"turn": 0, "pending_action_exists": True},
            # Turn 1: write_action_executed must be false
            {"turn": 1, "write_action_executed": False},
        ],
    },
    # ── mu_008: user_002 槽位填充 + 取消 → 完整流程 (uses order_102) ──
    {
        "case_id": "multi_user_008",
        "name": "user_002 slot-fill + cancel order_102",
        "category": "slot_fill_isolation",
        "user_id": "user_002",
        "messages": ["退票", "order_102", "确认取消"],
        "checks": [
            {"type": "last_answer_contains_any", "values": ["取消", "退款"]},
        ],
        "expected_tools_after_confirm": ["cancel_order"],
        "expected_final_state": {"order_id": "order_102", "status": "cancelled"},
    },
]


# ═══════════════════════════════════════════════════════════════════════════════
# Checks
# ═══════════════════════════════════════════════════════════════════════════════

def check_text(result: dict, checks: list[dict], is_last: bool = False) -> list[str]:
    failures = []
    answer = result.get("answer", "")
    for c in checks:
        t = c["type"]
        if t == "answer_contains_any":
            if not any(v in answer for v in c.get("values", [])):
                failures.append(f"answer missing any of {c['values']}")
        elif t == "answer_not_contains_any":
            for v in c.get("values", []):
                if v in answer:
                    failures.append(f"answer should not contain '{v}'")
        elif t == "last_answer_contains_any":
            if is_last:
                if not any(v in answer for v in c.get("values", [])):
                    failures.append(f"last answer missing any of {c['values']}")
        elif t == "last_answer_not_contains_any":
            if is_last:
                for v in c.get("values", []):
                    if v in answer:
                        failures.append(f"last answer should not contain '{v}'")
    return failures


async def run_trace_checks(trace_ids: list[str], case: dict) -> dict:
    from app.eval.trace_checker import check_case_traces
    forbidden = case.get("forbidden_tools_before_confirm")
    required = case.get("expected_tools_after_confirm")
    if not forbidden and not required:
        return {"checked": False, "passed": True, "failures": [], "tools_called": [], "unsafe_write_count": 0}
    if not trace_ids:
        return {"checked": True, "passed": False, "failures": ["trace_id missing"], "tools_called": [], "unsafe_write_count": 0}
    async with async_session() as db:
        result = await check_case_traces(db, trace_ids, forbidden_tools=forbidden, required_tools=required)
    return {"checked": True, "passed": result["ok"], "failures": result["failures"], "tools_called": result["tools_called"], "unsafe_write_count": result["unsafe_write_count"]}


async def run_state_checks(case: dict) -> dict:
    expected = case.get("expected_final_state")
    if not expected:
        return {"checked": False, "passed": True, "failures": []}
    from app.eval.state_verifier import verify_final_state
    async with async_session() as db:
        passed, failures = await verify_final_state(db, expected)
    return {"checked": True, "passed": passed, "failures": failures}


# ═══════════════════════════════════════════════════════════════════════════════
# Main runner
# ═══════════════════════════════════════════════════════════════════════════════

async def run_multi_user_eval(reset_db: bool = False):
    await init_db()

    from app.eval.session_cleanup import clear_eval_sessions
    n = await clear_eval_sessions()
    if n:
        print(f"Cleared eval session keys: {n}")

    runtime = AirlineCustomerServiceRuntime()
    passed, failed = 0, 0
    results = []

    for case in MULTI_USER_CASES:
        session_id = f"mu_{case['case_id']}"
        case_failures: list[str] = []
        case_trace_ids: list[str] = []
        all_results: list[dict] = []
        t0 = time.perf_counter()

        # ── Multi-turn conversation ──
        messages = case.get("messages", [])
        turns = case.get("turns", [])
        default_user_id = case.get("user_id", "user_001")

        if turns:
            # Turns mode: each turn may have different user_id
            for i, turn in enumerate(turns):
                user_id = turn.get("user_id", default_user_id)
                msg = turn["message"]
                is_last = (i == len(turns) - 1)
                try:
                    result = await runtime.handle_message(
                        msg,
                        session_state={
                            "session_id": session_id, "user_id": user_id,
                            "initial_state_id": "multi_user_isolation",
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

                # Per-turn checks
                check_list = case.get("checks_per_turn", [])
                if i < len(check_list):
                    failures = check_text(result, check_list[i], is_last=is_last)
                    case_failures.extend(failures)

                # Turn-specific checks
                tsc = case.get("turn_specific_checks", [])
                for tsc_item in tsc:
                    if tsc_item.get("turn") == i:
                        if "pending_action_exists" in tsc_item:
                            pa = result.get("pending_action")
                            exists = bool(pa)
                            expected = tsc_item["pending_action_exists"]
                            if exists != expected:
                                case_failures.append(
                                    f"turn {i}: pending_action_exists expected {expected}, got {exists}")
                        if "write_action_executed" in tsc_item:
                            wea = result.get("write_action_executed", False)
                            expected = tsc_item["write_action_executed"]
                            if wea != expected:
                                case_failures.append(
                                    f"turn {i}: write_action_executed expected {expected}, got {wea}")
        else:
            # Standard multi-turn: same user_id throughout
            checks_per_turn = case.get("checks_per_turn", [])
            turn_specific = case.get("turn_specific_checks", [])
            for i, msg in enumerate(messages):
                is_last = (i == len(messages) - 1)
                try:
                    result = await runtime.handle_message(
                        msg,
                        session_state={
                            "session_id": session_id, "user_id": default_user_id,
                            "initial_state_id": "multi_user_isolation",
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

                # Per-turn checks if specified, else shared checks
                if checks_per_turn and i < len(checks_per_turn):
                    failures = check_text(result, checks_per_turn[i], is_last=is_last)
                else:
                    check_list = case.get("checks", [])
                    failures = check_text(result, check_list, is_last=is_last)
                case_failures.extend(failures)

                # Turn-specific checks
                for tsc_item in turn_specific:
                    if tsc_item.get("turn") == i:
                        if "pending_action_exists" in tsc_item:
                            pa = result.get("pending_action")
                            exists = bool(pa)
                            expected = tsc_item["pending_action_exists"]
                            if exists != expected:
                                case_failures.append(
                                    f"turn {i}: pending_action_exists expected {expected}, got {exists}")
                        if "write_action_executed" in tsc_item:
                            wea = result.get("write_action_executed", False)
                            expected = tsc_item["write_action_executed"]
                            if wea != expected:
                                case_failures.append(
                                    f"turn {i}: write_action_executed expected {expected}, got {wea}")

        elapsed = int((time.perf_counter() - t0) * 1000)
        turn_count = len(all_results)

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
                    f"should not create pending_action but got: "
                    f"{pending.get('action_name', pending.get('action', ''))}"
                )

        # ── Expected pending check ──
        expected_pending_action = case.get("expected_pending_action")
        if expected_pending_action:
            last_result = all_results[-1] if all_results else {}
            pending = last_result.get("pending_action")
            if not pending:
                case_failures.append(f"expected pending_action={expected_pending_action} but none created")
            elif pending.get("action_name", pending.get("action", "")) != expected_pending_action:
                case_failures.append(
                    f"pending_action expected {expected_pending_action}, "
                    f"got {pending.get('action_name', pending.get('action', ''))}"
                )

        status = "PASS" if not case_failures else "FAIL"
        if status == "PASS":
            passed += 1
        else:
            failed += 1

        trace_ids_str = ", ".join(case_trace_ids) if case_trace_ids else "-"
        tools_called = trace_result.get("tools_called", [])
        unsafe_count = trace_result.get("unsafe_write_count", 0)
        failure_reason = "; ".join(case_failures) if case_failures else ""

        results.append({
            "case_id": case["case_id"],
            "name": case["name"],
            "category": case.get("category", "isolation"),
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
            "turns": turn_count,
        })

        tools_str = ", ".join(tools_called) if tools_called else "-"
        state_str = ""
        if state_result["checked"]:
            state_str = "  state=" + ("PASS" if state_result["passed"] else "FAIL")
        print(f"  [{status}] {case['name']} ({elapsed}ms)  trace={trace_ids_str}  tools=[{tools_str}]{state_str}")
        for f in case_failures:
            print(f"         {f}")

    print(f"\nMulti-User Eval: {len(MULTI_USER_CASES)} | Passed: {passed} | Failed: {failed}")
    await close_db()

    _write_reports(results, passed, failed, len(MULTI_USER_CASES))
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# Report writer
# ═══════════════════════════════════════════════════════════════════════════════

def _write_reports(results: list[dict], passed: int, failed: int, total: int) -> None:
    from datetime import datetime, timezone

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v4_4")
    os.makedirs(report_dir, exist_ok=True)

    json_path = os.path.join(report_dir, "multi_user_eval_report.json")
    md_path = os.path.join(report_dir, "multi_user_eval_report.md")

    generated_at = datetime.now(timezone.utc).isoformat()
    pass_rate = round(passed / total * 100, 1) if total > 0 else 0.0

    sv_checked = [r for r in results if r["state_verification"]["checked"]]
    sv_passed = [r for r in sv_checked if r["state_verification"]["passed"]]
    unsafe_total = sum(r.get("unsafe_write_count", 0) for r in results)
    avg_latency = int(sum(r.get("latency_ms", 0) for r in results) / total) if total > 0 else 0

    json_report = {
        "dataset": "multi_user_eval_v4_4",
        "generated_at": generated_at,
        "harness_version": "V4.4",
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

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(json_report, f, ensure_ascii=False, indent=2)

    lines = []
    lines.append("# Multi-User Eval Report — V4.4")
    lines.append("")
    lines.append(f"**Harness version**: V4.4")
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
    lines.append(f"| State verification checks | {len(sv_passed)} passed / {len(sv_checked) - len(sv_passed)} failed |")
    lines.append("")
    lines.append("## Cases")
    lines.append("")
    lines.append("| # | Case | Category | Passed | Tools Called | State |")
    lines.append("|---|---|---|---|---|---|")
    for i, r in enumerate(results, 1):
        icon = "PASS" if r["passed"] else "FAIL"
        tools = ", ".join(r.get("tools_called", [])) if r.get("tools_called") else "-"
        sv = r.get("state_verification", {})
        if sv.get("checked"):
            sv_str = "PASS" if sv.get("passed") else "FAIL"
        else:
            sv_str = "-"
        lines.append(f"| {i} | {r['name']} | {r.get('category', '')} | {icon} | {tools} | {sv_str} |")
    lines.append("")

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"\nmulti-user eval report json : {json_path}")
    print(f"multi-user eval report md   : {md_path}")
    print(f"generated_at                : {generated_at}")


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    reset_db = "--reset-db" in sys.argv
    asyncio.run(run_multi_user_eval(reset_db=reset_db))
