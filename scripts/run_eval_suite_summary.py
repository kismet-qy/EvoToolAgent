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
}


def main():
    if "--commands" in sys.argv:
        print("Eval Commands:\n")
        for name, cmd in COMMANDS.items():
            print(f"  # {name}")
            print(f"  {cmd}\n")
        return

    print(f"{'Eval Suite':<25} {'Status':<10} {'Passed/Total':<15}")
    print("-" * 52)

    for name, path in REPORTS.items():
        full_path = os.path.join(os.path.dirname(__file__), "..", path)
        if os.path.exists(full_path):
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                s = data.get("summary", {})
                total = s.get("total", "?")
                passed = s.get("passed", "?")
                status = "PASS" if passed == total else f"{passed}/{total}"
            except Exception:
                status = "error"
                passed, total = "?", "?"
        else:
            status = "not run"
            passed, total = "-", "-"
        print(f"  {name:<23} {status:<10} {passed}/{total}")


if __name__ == "__main__":
    main()
