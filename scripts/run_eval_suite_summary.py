"""Eval Suite Summary — read latest reports and print summary table.

Usage:
  python scripts/run_eval_suite_summary.py           # print summary
  python scripts/run_eval_suite_summary.py --commands # print commands only
"""

import json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

REPORTS = {
    "smoke": "reports/eval_report.json",
    "dialogue_state": "reports/v3_3/dialogue_state_eval_report.json",
    "session_context": "reports/v2_12/session_context_eval_report.json",
    "gated_rag": "reports/v2_8/gated_rag_chat_eval_report.json",
    "order_aware_rag": "reports/v2_10/order_aware_rag_eval_report.json",
    "rag_scale": "reports/rag_scale_eval_report.json",
    "redis_session": "reports/v3_5/redis_session_eval_report.json",
    "mcp_tools": "reports/v3_6/mcp_tools_eval_report.json",
    "formal_eval": "reports/v3_7/formal_eval_report.json",
    "tau_style_eval": "reports/v3_8/tau_style_eval_report.json",
    "multi_user": "reports/v4_4/multi_user_eval_report.json",
}

COMMANDS = {
    "smoke": "python scripts/seed_db.py --reset && python scripts/run_smoke_eval.py",
    "dialogue_state": "python scripts/run_dialogue_state_eval.py",
    "session_context": "python scripts/run_session_context_eval.py",
    "gated_rag": "RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_gated_rag_chat_eval.py",
    "order_aware_rag": "RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_order_aware_rag_eval.py",
    "rag_scale": "python scripts/run_rag_scale_eval.py",
    "redis_session": "USE_REDIS_SESSION=true python scripts/run_redis_session_eval.py",
    "mcp_tools": "python scripts/run_mcp_tools_eval.py",
    "formal_eval": "python scripts/run_formal_eval.py",
    "tau_style_eval": "python scripts/run_tau_style_eval.py",
    "multi_user": "python scripts/seed_db.py --reset && python scripts/run_multi_user_eval.py",
}


def _parse_standard(data: dict) -> tuple[str, str]:
    """Parse standard {total, passed, failed} summary."""
    s = data.get("summary", {})
    total = s.get("total", "?")
    passed = s.get("passed", "?")
    status = "PASS" if passed == total else "FAIL"
    return status, f"{passed}/{total}"


def _parse_rag_scale(data: dict) -> tuple[str, str]:
    """Parse RAG scale with per-backend results."""
    s = data.get("summary", {})
    parts = []
    all_pass = True
    for bk in ("metadata_keyword", "bm25"):
        br = s.get(bk)
        if br and isinstance(br, dict):
            bp = br.get("passed", "?")
            bt = br.get("total", "?")
            parts.append(f"{bk} {bp}/{bt}")
            if bp != bt:
                all_pass = False
    if not parts:
        return "UNKNOWN", "schema not parsed"
    # Both backends pass if >= 95% (RAG scale is approximate-retrieval, not exact-match)
    ok = True
    for bk in ("metadata_keyword", "bm25"):
        br = s.get(bk)
        if br and isinstance(br, dict):
            bp = br.get("passed", 0)
            bt = br.get("total", 1)
            if bt > 0 and bp / bt < 0.95:
                ok = False
    status = "PASS" if ok else "FAIL"
    return status, "; ".join(parts)


def _parse_tau_style(data: dict) -> tuple[str, str]:
    """Parse Tau-style with tasks/trials."""
    s = data.get("summary", {})
    tasks_total = s.get("tasks", "?")
    # Key name has ^3 character
    tasks_passed = s.get("task_pass^3", s.get("task_pass_k", s.get("passed", "?")))
    # Also try keys without ^
    for k in s:
        if "task_pass" in k:
            tasks_passed = s[k]
            break
    trials_total = s.get("trials_total", "?")
    trials_passed = s.get("trials_passed", "?")
    k_val = data.get("k", 3)

    task_ok = tasks_passed == tasks_total
    trial_ok = trials_passed == trials_total
    status = "PASS" if (task_ok and trial_ok) else "FAIL"
    return status, f"tasks {tasks_passed}/{tasks_total} pass^{k_val}; trials {trials_passed}/{trials_total}"


def _parse_formal(data: dict) -> tuple[str, str]:
    """Parse Formal Eval with setup_errors distinguished."""
    s = data.get("summary", {})
    total = s.get("total", 0)
    passed = s.get("passed", 0)
    failed = s.get("failed", 0)
    setup_errors = sum(1 for c in data.get("cases", []) if c.get("setup_error"))
    status = "PASS" if passed == total else "FAIL"
    detail = f"{passed}/{total}"
    if setup_errors:
        detail += f" ({setup_errors} setup_err)"
    return status, detail


def main():
    if "--commands" in sys.argv:
        print("Eval Commands:\n")
        for name, cmd in COMMANDS.items():
            print(f"  # {name}")
            print(f"  {cmd}\n")
        return

    # Parser dispatch by report name
    PARSERS = {
        "rag_scale": _parse_rag_scale,
        "tau_style_eval": _parse_tau_style,
        "formal_eval": _parse_formal,
    }

    print(f"{'Eval Suite':<25} {'Status':<8} {'Result'}")
    print("-" * 65)

    for name, path in REPORTS.items():
        full_path = os.path.join(os.path.dirname(__file__), "..", path)
        if not os.path.exists(full_path):
            print(f"  {name:<23} {'not run':<8} {'-'}")
            continue

        try:
            with open(full_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            parser = PARSERS.get(name)
            if parser:
                status, detail = parser(data)
            else:
                status, detail = _parse_standard(data)

        except Exception as e:
            status = "error"
            detail = str(e)[:40]

        print(f"  {name:<23} {status:<8} {detail}")


if __name__ == "__main__":
    main()
