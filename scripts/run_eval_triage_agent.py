"""EvalTriageSubAgent runner — analyze eval reports without /chat calls.

Usage:
  python scripts/run_eval_triage_agent.py
"""

import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime, timezone

from app.subagents.eval_triage import triage_all_reports

REPORT_PATHS = {
    "formal_v3_7": "reports/v3_7/formal_eval_report.json",
    "tau_style_v3_8": "reports/v3_8/tau_style_eval_report.json",
    "rag_scale": "reports/rag_scale_eval_report.json",
}


def _load_failures(data: dict, suite: str) -> list[dict]:
    if suite == "tau_style_v3_8":
        return [t for t in data.get("task_results", []) if not t.get("task_success")]
    if suite == "rag_scale":
        return data.get("failed_cases", [])
    return [c for c in data.get("cases", []) if not c.get("passed")]


def main():
    reports = {}
    for suite, path in REPORT_PATHS.items():
        full = os.path.join(os.path.dirname(__file__), "..", path)
        if os.path.exists(full):
            with open(full, "r", encoding="utf-8") as f:
                data = json.load(f)
            failures = _load_failures(data, suite)
            if failures:
                reports[suite] = failures

    if not reports:
        print("No active eval failures detected.")
        return

    findings = triage_all_reports(reports)

    # Count labels
    from collections import Counter
    label_counts = Counter(f["label"] for f in findings)

    print("Eval Triage Report")
    print(f"{'='*80}")
    print("\n## Summary\n")
    print(f"| Label | Count |")
    print(f"|---|---|")
    for label, count in label_counts.most_common():
        print(f"| {label} | {count} |")

    print(f"\n## Findings ({len(findings)} total)\n")
    for f in findings:
        print(f"| {f['eval_suite']} | {f['case_id']} | {f['label']} | {f['evidence'][:80]} | {f['recommended_action'][:60]} |")

    print(f"\n## Runtime Bug Candidates\n")
    bugs = [f for f in findings if f["label"] == "runtime_bug"]
    if bugs:
        for b in bugs:
            print(f"- {b['eval_suite']}/{b['case_id']}: {b['evidence'][:100]}")
    else:
        print("No runtime bugs found.")

    # Write JSON report
    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports")
    os.makedirs(report_dir, exist_ok=True)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": dict(label_counts),
        "findings": findings,
        "runtime_bug_candidates": [f for f in findings if f["label"] == "runtime_bug"],
    }
    json_path = os.path.join(report_dir, "eval_triage_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\nReport: {json_path}")


if __name__ == "__main__":
    main()
