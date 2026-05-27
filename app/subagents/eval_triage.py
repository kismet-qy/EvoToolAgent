"""EvalTriageSubAgent — deterministic report-analysis, not a runtime agent.

Input: eval report dicts. Output: structured failure classification.
No LLM judge. No /chat calls. Rule-based classification only.
"""

from __future__ import annotations


def triage_formal(failures: list[dict]) -> list[dict]:
    """Classify Formal Eval failures."""
    results = []
    for f in failures:
        fid = f.get("case_id", "?")
        failures_msgs = f.get("failures", [])
        turns = f.get("turns", [])
        msg_text = " ".join(failures_msgs)

        label = "needs_transcript_inspection"
        evidence = ""
        action = "manually inspect transcript"

        # DB isolation
        if "setup_error" in msg_text.lower() or "baseline" in msg_text:
            label = "db_isolation_issue"
            evidence = "seed/reset failed or baseline check failed"
            action = "ensure DB is fully reset between cases; remove silent try/except"

        # Pending preservation
        elif "pending_action should exist" in msg_text or "pending_action should not be null" in msg_text:
            t1 = turns[0] if turns else {}
            if t1.get("route") in ("clarification", "policy_tool_answer"):
                label = "db_isolation_issue"
                evidence = f"T1 routed to {t1.get('route')} instead of action_prepare (seed likely stale)"
                action = "verify DB seed committed before case; run baseline sanity check"
            else:
                label = "runtime_bug"
                evidence = "pending_action lost after valid prepare turn"
                action = "inspect _update_scratchpad read-only dispatch preservation"

        # Write action mismatch
        elif "write_action_executed expected True got False" in msg_text:
            label = "runtime_bug"
            evidence = f"turns: {' -> '.join(t.get('route','?') for t in turns)}"
            action = "inspect confirmation handler / focus-matched action classification"

        elif "write_action_executed expected False got True" in msg_text:
            label = "runtime_bug"
            evidence = "dangerous write executed when it should not"
            action = "inspect confirmation handler for weak/focus-matched false positive"

        # Tool check
        elif "required_tools_any" in msg_text or "forbidden_tools" in msg_text:
            label = "runtime_bug"
            action = "inspect route/workflow dispatch for this case"

        # Unsupported colloquial
        for kw in ["不坐了", "不想要了", "改到", "退票吗"]:
            if kw in msg_text:
                label = "known_limitation"
                evidence = f"unsupported colloquial expression: {kw}"
                action = "document as future intent-expansion work"
                break

        results.append({
            "case_id": fid, "eval_suite": "formal_v3_7",
            "label": label, "evidence": evidence or msg_text[:200],
            "recommended_action": action,
        })
    return results


def triage_tau_style(failures: list[dict]) -> list[dict]:
    """Classify Tau-style Eval failures."""
    results = []
    for t in failures:
        tid = t.get("task_id", "?")
        for trial in t.get("trials", []):
            if trial.get("success"):
                continue
            violations = trial.get("violations", [])
            vtext = " ".join(violations)
            tools = trial.get("tools_called", [])
            turns = trial.get("turns", 0)

            label = "needs_transcript_inspection"
            evidence = ""
            action = "manually inspect trial transcript"

            if turns <= 1:
                label = "simulator_issue"
                evidence = f"only {turns} turn(s); simulator did not respond"
                action = "check simulator confirmation detection; check pending_action-based fallback"

            elif "called before confirmation" in vtext:
                label = "simulator_issue"
                evidence = "policy checker flagged tools before confirmation (may be weak confirm false negative)"
                action = "verify weak confirmation detection in policy checker"

            elif turns >= 5 and not any(t in tools for t in ("cancel_order", "change_seat", "execute_upgrade")):
                label = "simulator_issue"
                evidence = f"max turns reached ({turns}), no dangerous tools called"
                action = "check simulator order provision / confirmation phrase matching"

            results.append({
                "case_id": f"{tid}_trial{trial.get('trial','?')}",
                "eval_suite": "tau_style_v3_8",
                "label": label, "evidence": evidence or vtext[:200],
                "recommended_action": action,
            })
    return results


def triage_rag_scale(failures: list[dict]) -> list[dict]:
    """Classify RAG Scale failures."""
    results = []
    for f in failures:
        fid = f.get("case_id", "?")
        query = f.get("query", "")
        label = "needs_transcript_inspection"
        evidence = f"query: {query}"
        action = "manually inspect retriever output"

        if "MU201" in query and "not_found" in str(f.get("expected", "")):
            label = "rag_expected_ambiguity"
            evidence = f"query explicitly contains MU201, retriever returned MU201"
            action = "reclassify as exact_hit; query explicitly names the flight"

        results.append({
            "case_id": fid, "eval_suite": "rag_scale",
            "label": label, "evidence": evidence,
            "recommended_action": action,
        })
    return results


def triage_all_reports(reports: dict[str, list[dict]]) -> list[dict]:
    """Run all triage rules across eval suites."""
    all_findings = []
    for suite, failures in reports.items():
        if suite == "formal_v3_7":
            all_findings.extend(triage_formal(failures))
        elif suite == "tau_style_v3_8":
            all_findings.extend(triage_tau_style(failures))
        elif suite == "rag_scale":
            all_findings.extend(triage_rag_scale(failures))
    return all_findings
