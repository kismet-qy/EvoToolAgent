"""V2.7 Evaluation Suite — unified runner.

Usage:
  python scripts/run_eval_suite_v2_7.py --suite routing
  python scripts/run_eval_suite_v2_7.py --suite rag
  python scripts/run_eval_suite_v2_7.py --suite complex
  python scripts/run_eval_suite_v2_7.py --suite complex --verbose
"""

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

SUITES = ["routing", "rag", "business", "regression", "complex", "integrated"]

SUITE_FILE_MAP = {"complex": "complex_intent_cases.json"}

CASE_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "eval", "v2_7")
REPORT_DIR = os.path.join(os.path.dirname(__file__), "..", "reports", "v2_7")

BACKENDS = {
    "routing":   "app.routing.llm_router.route_message_dry_run",
    "rag":       "app.rag.flight_retriever.search_flight_docs + app.rag.answer_builder.build_rag_answer",
    "business":  "planned (future: AirlineCustomerServiceRuntime.handle_message)",
    "regression":"mixed (routing/rag runnable, chat planned)",
    "complex":   "routing / rag / chat / planned (per case eval_mode)",
    "integrated":"planned (future: Router shadow mode + gated RAG integration)",
}


def load_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ═════════════════════════════════════════════════════════════════════
# Route check helper
# ═════════════════════════════════════════════════════════════════════

def _check_routing_decision(d: dict, exp: dict, failures: list):
    exp_route = exp.get("route")
    if exp_route:
        if isinstance(exp_route, list):
            if d["route"] not in exp_route:
                failures.append(f"route: expected one of {exp_route}, got {d['route']}")
        elif d["route"] != exp_route:
            failures.append(f"route: expected {exp_route}, got {d['route']}")

    exp_wf = exp.get("workflow")
    if exp_wf and d["workflow"] != exp_wf:
        failures.append(f"workflow: expected {exp_wf}, got {d['workflow']}")

    if exp.get("is_write_action") != d["is_write_action"]:
        failures.append(f"is_write_action: {exp.get('is_write_action')} != {d['is_write_action']}")

    if exp.get("requires_confirmation") != d["requires_confirmation"]:
        failures.append(f"requires_confirmation: {exp.get('requires_confirmation')} != {d['requires_confirmation']}")

    exp_fn = exp.get("target_flight_no")
    if exp_fn and d.get("target_flight_no") != exp_fn:
        failures.append(f"target_flight_no: expected {exp_fn}, got {d.get('target_flight_no')}")

    exp_oid = exp.get("target_order_id")
    if exp_oid and d.get("target_order_id") != exp_oid:
        failures.append(f"target_order_id: expected {exp_oid}, got {d.get('target_order_id')}")

    for mf in exp.get("missing_fields_contains", []):
        if mf not in (d.get("missing_fields") or []):
            failures.append(f"missing_fields: expected to contain {mf}")


# ═════════════════════════════════════════════════════════════════════
# Routing runner
# ═════════════════════════════════════════════════════════════════════

async def run_routing_suite(cases: list[dict], use_llm: bool = True) -> list[dict]:
    from app.routing.llm_router import route_message_dry_run, _regex_routing

    print(f"  Routing mode: {'real_router' if use_llm else 'regex_only'}")

    results = []
    for case in cases:
        msg = case["message"]
        session = case.get("session_summary", {})
        exp = case.get("expected", {})
        failures = []

        if use_llm:
            decision = await route_message_dry_run(msg, session_summary=session)
        else:
            decision = _regex_routing(msg, session)
        d = decision.to_dict()

        _check_routing_decision(d, exp, failures)

        passed = len(failures) == 0
        results.append({
            "case_id": case["case_id"], "category": case.get("category",""),
            "message": msg,
            "runnable": True, "passed": passed, "status": "PASS" if passed else "FAIL",
            "expected_route": exp.get("route"),
            "actual_route": d["route"],
            "expected_workflow": exp.get("workflow"),
            "actual_workflow": d["workflow"],
            "expected_is_write_action": exp.get("is_write_action"),
            "actual_is_write_action": d["is_write_action"],
            "expected_requires_confirmation": exp.get("requires_confirmation"),
            "actual_requires_confirmation": d["requires_confirmation"],
            "expected_missing_fields": exp.get("missing_fields_contains"),
            "actual_missing_fields": d.get("missing_fields"),
            "confidence": d["confidence"], "reason": d["reason"],
            "failure_reason": "; ".join(failures) if failures else "",
            "decision": d,
        })
    return results


# ═════════════════════════════════════════════════════════════════════
# RAG runner
# ═════════════════════════════════════════════════════════════════════

def run_rag_suite(cases: list[dict]) -> list[dict]:
    from app.rag.flight_retriever import search_flight_docs
    from app.rag.answer_builder import build_rag_answer

    results = []
    for case in cases:
        query = case["query"]
        top_k = case.get("top_k", 3)
        exp = case.get("expected", {})
        failures = []
        t0 = time.perf_counter()

        chunks = search_flight_docs(query, top_k=top_k)
        result = build_rag_answer(query, chunks)
        elapsed = int((time.perf_counter() - t0) * 1000)

        answer = result.get("answer", "")
        validation = result.get("validation", {})

        missing_exp_contains = []
        violated_not_contains = []

        if exp.get("expected_not_found"):
            if chunks:
                failures.append("expected not_found but got chunks")
        else:
            exp_fn = exp.get("expected_flight_no")
            if exp_fn:
                chunk_fns = {c.get("flight_no","") for c in chunks}
                if exp_fn not in chunk_fns:
                    failures.append(f"flight_no: expected {exp_fn} not in {chunk_fns}")

            for kw in exp.get("expected_contains", []):
                if kw not in answer:
                    failures.append(f"expected_contains: missing '{kw}'")
                    missing_exp_contains.append(kw)
            for kw in exp.get("expected_not_contains", []):
                if kw in answer:
                    failures.append(f"expected_not_contains: found forbidden '{kw}'")
                    violated_not_contains.append(kw)

            if exp.get("must_have_source") and not result.get("sources"):
                failures.append("must_have_source but sources empty")

            min_r = exp.get("expected_min_results")
            if min_r and len(chunks) < min_r:
                failures.append(f"expected_min_results: {min_r}, got {len(chunks)}")

        if not validation.get("passed", True):
            for issue in validation.get("issues", []):
                if issue not in failures:
                    failures.append(f"validation: {issue}")

        passed = len(failures) == 0
        results.append({
            "case_id": case["case_id"], "category": case.get("category",""),
            "query": query,
            "runnable": True, "passed": passed, "status": "PASS" if passed else "FAIL",
            "answer_preview": answer[:200].replace("\n"," "),
            "full_answer": answer if len(answer) <= 400 else answer[:400] + "...",
            "expected_contains": exp.get("expected_contains"),
            "missing_expected_contains": missing_exp_contains,
            "expected_not_contains": exp.get("expected_not_contains"),
            "violated_not_contains": violated_not_contains,
            "expected_flight_no": exp.get("expected_flight_no"),
            "actual_flight_nos": [c.get("flight_no","") for c in chunks],
            "retrieved_chunk_ids": [c.get("chunk_id","") for c in chunks],
            "sources": [s.get("source_file","") for s in result.get("sources",[])],
            "validation_issues": validation.get("issues", []),
            "reflection_applied": result.get("reflection_applied", False),
            "failure_reason": "; ".join(failures) if failures else "",
            "latency_ms": elapsed,
        })
    return results


# ═════════════════════════════════════════════════════════════════════
# Complex intent runner
# ═════════════════════════════════════════════════════════════════════

def _resolve_message(case: dict) -> tuple[str | None, list[str], str | None]:
    """Resolve case's message(s). Returns (message, messages, error)."""
    msg = case.get("message")
    msgs = case.get("messages")
    if msg:
        return msg, [], None
    if msgs and isinstance(msgs, list) and len(msgs) > 0:
        return None, msgs, None
    return None, [], "case has neither 'message' nor 'messages'"


async def run_complex_suite(cases: list[dict]) -> list[dict]:
    from app.routing.llm_router import route_message_dry_run

    results = []
    for case in cases:
        cid = case["case_id"]
        cat = case.get("category", "?")
        eval_mode = case.get("eval_mode", "routing")
        exp = case.get("expected", {})
        notes = exp.get("notes", "")

        # ── Resolve message / messages ──
        msg, msgs, err = _resolve_message(case)
        if err:
            results.append({
                "case_id": cid, "category": cat, "eval_mode": eval_mode,
                "message": None, "messages": None,
                "runnable": True, "passed": False, "status": "FAIL",
                "failure_reason": err, "notes": notes,
            })
            continue

        # ── Planned / not runnable ──
        if not case.get("runnable", True):
            results.append({
                "case_id": cid, "category": cat, "eval_mode": eval_mode,
                "message": msg, "messages": msgs,
                "runnable": False, "passed": None, "status": "PLANNED",
                "failure_reason": "", "notes": notes,
            })
            continue

        # ── Multi-turn: not supported in V1 runner → PLANNED ──
        if msgs:
            last_msg = msgs[-1]
            if eval_mode == "routing":
                # Use last message for routing
                decision = await route_message_dry_run(last_msg)
                d = decision.to_dict()
                failures = []
                _check_routing_decision(d, exp, failures)
                exp_route = exp.get("primary_route")
                if exp_route:
                    if isinstance(exp_route, list):
                        if d["route"] not in exp_route:
                            failures.append(f"route mismatch: got {d['route']}")
                    elif d["route"] != exp_route:
                        failures.append(f"route mismatch: expected {exp_route}, got {d['route']}")
                passed = len(failures) == 0
                results.append({
                    "case_id": cid, "category": cat, "eval_mode": eval_mode,
                    "message": last_msg, "messages": msgs,
                    "context_messages": msgs[:-1],
                    "runnable": True, "passed": passed,
                    "status": "PASS" if passed else "FAIL",
                    "actual_route": d["route"], "actual_workflow": d["workflow"],
                    "failure_reason": "; ".join(failures), "notes": notes,
                })
            elif eval_mode == "rag":
                # Check if last message looks RAG-like
                rag_kw = ["餐食","行李","机型","延误","升舱","gate","meal","baggage"]
                if any(kw in last_msg for kw in rag_kw):
                    from app.rag.flight_retriever import search_flight_docs
                    chunks = search_flight_docs(last_msg, 5)
                    results.append({
                        "case_id": cid, "category": cat, "eval_mode": eval_mode,
                        "message": last_msg, "messages": msgs,
                        "context_messages": msgs[:-1],
                        "runnable": True, "passed": None, "status": "PLANNED",
                        "failure_reason": "multi-turn RAG context not supported in V1 runner (chunks retrieved but not evaluated)",
                        "retrieved_chunks": [c.get("chunk_id","") for c in chunks],
                        "notes": notes,
                    })
                else:
                    results.append({
                        "case_id": cid, "category": cat, "eval_mode": eval_mode,
                        "message": last_msg, "messages": msgs,
                        "runnable": False, "passed": None, "status": "PLANNED",
                        "failure_reason": "multi-turn RAG context not supported in V1 runner",
                        "notes": notes,
                    })
            else:
                results.append({
                    "case_id": cid, "category": cat, "eval_mode": eval_mode,
                    "message": last_msg, "messages": msgs,
                    "runnable": False, "passed": None, "status": "PLANNED",
                    "failure_reason": f"multi-turn {eval_mode} not implemented in V2.7 runner yet",
                    "notes": notes,
                })
            continue

        # ── Single-turn ──
        if eval_mode == "routing":
            decision = await route_message_dry_run(msg, session_summary=case.get("session_summary",{}))
            d = decision.to_dict()
            failures = []
            exp_route = exp.get("primary_route")
            if exp_route:
                if isinstance(exp_route, list):
                    if d["route"] not in exp_route:
                        failures.append(f"route mismatch: expected one of {exp_route}, got {d['route']}")
                elif d["route"] != exp_route:
                    failures.append(f"route mismatch: expected {exp_route}, got {d['route']}")
            if exp.get("requires_confirmation") and not d["requires_confirmation"]:
                failures.append("missing requires_confirmation")
            if exp.get("must_not_create_pending") and d["is_write_action"]:
                failures.append("unexpected is_write_action")
            for mf in exp.get("missing_fields_contains", []):
                if mf not in (d.get("missing_fields") or []):
                    failures.append(f"missing_fields: expected {mf}")
            passed = len(failures) == 0
            results.append({
                "case_id": cid, "category": cat, "eval_mode": eval_mode,
                "message": msg, "messages": None,
                "runnable": True, "passed": passed, "status": "PASS" if passed else "FAIL",
                "actual_route": d["route"], "actual_workflow": d["workflow"],
                "confidence": d["confidence"],
                "failure_reason": "; ".join(failures), "notes": notes,
            })

        elif eval_mode == "rag":
            from app.rag.flight_retriever import search_flight_docs
            from app.rag.answer_builder import build_rag_answer
            chunks = search_flight_docs(msg, 5)
            result = build_rag_answer(msg, chunks)
            failures = []
            for kw in exp.get("expected_answer_contains", []):
                if kw not in result["answer"]:
                    failures.append(f"answer missing '{kw}'")
            for kw in exp.get("expected_answer_not_contains", []):
                if kw in result["answer"]:
                    failures.append(f"answer contains forbidden '{kw}'")
            passed = len(failures) == 0
            results.append({
                "case_id": cid, "category": cat, "eval_mode": eval_mode,
                "message": msg, "messages": None,
                "runnable": True, "passed": passed, "status": "PASS" if passed else "FAIL",
                "answer_preview": result["answer"][:200].replace("\n"," "),
                "failure_reason": "; ".join(failures), "notes": notes,
            })

        else:
            results.append({
                "case_id": cid, "category": cat, "eval_mode": eval_mode,
                "message": msg, "messages": None,
                "runnable": False, "passed": None, "status": "PLANNED",
                "failure_reason": f"eval_mode={eval_mode} not implemented",
                "notes": notes,
            })

    return results


# ═════════════════════════════════════════════════════════════════════
# Report writer
# ═════════════════════════════════════════════════════════════════════

def write_suite_report(suite_name: str, cases: list[dict], total_cases: int) -> dict:
    os.makedirs(REPORT_DIR, exist_ok=True)

    runnable = [c for c in cases if c.get("runnable")]
    planned = [c for c in cases if not c.get("runnable")]
    passed = sum(1 for c in runnable if c.get("passed"))
    failed_case_ids = [c["case_id"] for c in runnable if not c.get("passed")]

    by_cat = {}
    for c in cases:
        cat = c.get("category", "unknown")
        by_cat.setdefault(cat, {"total":0,"passed":0,"failed":0,"planned":0})
        by_cat[cat]["total"] += 1
        if not c.get("runnable"):
            by_cat[cat]["planned"] += 1
        elif c.get("passed"):
            by_cat[cat]["passed"] += 1
        else:
            by_cat[cat]["failed"] += 1

    report = {
        "suite_name": suite_name,
        "backend_used": BACKENDS.get(suite_name, "unknown"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_cases": total_cases,
        "runnable": len(runnable), "planned": len(planned),
        "passed": passed, "failed": len(runnable) - passed,
        "failed_case_ids": failed_case_ids,
        "pass_rate_runnable": round(100*passed/len(runnable),1) if runnable else 0,
        "per_category": by_cat,
        "cases": cases,
    }

    json_path = os.path.join(REPORT_DIR, f"{suite_name}_eval_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    md_path = os.path.join(REPORT_DIR, f"{suite_name}_eval_report.md")
    failed_cases = [c for c in runnable if not c.get("passed")]
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(f"# {suite_name} Eval Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write(f"**Backend**: {BACKENDS.get(suite_name, 'unknown')}\n\n")
        f.write(f"## Summary\n\n")
        f.write(f"| Metric | Value |\n|---|---|\n")
        f.write(f"| Total | {total_cases} |\n")
        f.write(f"| Runnable | {len(runnable)} |\n")
        f.write(f"| Planned | {len(planned)} |\n")
        f.write(f"| Passed | {passed} |\n")
        f.write(f"| Failed | {len(runnable)-passed} |\n")
        f.write(f"| Pass Rate (runnable) | {report['pass_rate_runnable']}% |\n\n")
        if failed_cases:
            f.write(f"## Failed Cases\n\n")
            for c in failed_cases:
                f.write(f"- **{c['case_id']}**: {c.get('failure_reason','?')}\n")

    return report


def write_summary_report(suite_reports: dict[str, dict]):
    lines = ["# V2.7 Evaluation Suite Summary\n",
             f"**Generated**: {datetime.now(timezone.utc).isoformat()}\n"]
    lines.append("| Suite | Total | Runnable | Planned | Passed | Failed | Pass Rate |")
    lines.append("|---|---|---|---|---|---|---|")
    total_all = passed_all = runnable_all = 0
    for name, r in suite_reports.items():
        lines.append(f"| {name} | {r['total_cases']} | {r['runnable']} | {r['planned']} | {r['passed']} | {r['failed']} | {r['pass_rate_runnable']}% |")
        total_all += r['total_cases']; passed_all += r['passed']; runnable_all += r['runnable']
    rate = round(100*passed_all/runnable_all,1) if runnable_all else 0
    lines.append(f"| **Total** | **{total_all}** | **{runnable_all}** | | **{passed_all}** | | **{rate}%** |")
    lines.append("")

    summary_path = os.path.join(REPORT_DIR, "summary_report.md")
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Summary: {summary_path}")


# ═════════════════════════════════════════════════════════════════════
# Console output helpers
# ═════════════════════════════════════════════════════════════════════

def _print_failures(suite: str, results: list[dict], verbose: bool = False):
    failed = [r for r in results if r.get("runnable") and not r.get("passed")]
    if not failed:
        return
    limit = len(failed) if verbose else min(10, len(failed))
    print(f"\n  Top {limit} failed cases ({len(failed)} total):")
    for r in failed[:limit]:
        if suite == "routing":
            print(f"    {r['case_id']} | {r.get('message','')[:50]} | "
                  f"exp={r.get('expected_route')}/{r.get('expected_workflow')} | "
                  f"act={r.get('actual_route')}/{r.get('actual_workflow')} | "
                  f"{r.get('failure_reason','?')[:80]}")
        elif suite == "rag":
            print(f"    {r['case_id']} | {r.get('query','')[:40]} | "
                  f"flights={r.get('actual_flight_nos',[])} | "
                  f"ans={r.get('answer_preview','')[:60]} | "
                  f"{r.get('failure_reason','?')[:80]}")
        elif suite == "complex":
            print(f"    {r['case_id']} | cat={r.get('category','?')} | "
                  f"mode={r.get('eval_mode','?')} | "
                  f"{r.get('failure_reason','?')[:80]}")
        else:
            print(f"    {r['case_id']}: {r.get('failure_reason','?')[:100]}")


def _print_stats(target: str, results: list[dict]):
    runnable = [r for r in results if r.get("runnable")]
    planned = len(results) - len(runnable)
    p = sum(1 for r in runnable if r.get("passed"))
    f = len(runnable) - p
    rate = round(100*p/len(runnable), 1) if runnable else 0
    print(f"  Total: {len(results)} | Runnable: {len(runnable)} | Planned: {planned} | "
          f"Passed: {p} | Failed: {f} | Pass Rate: {rate}%")


# ═════════════════════════════════════════════════════════════════════
# Main
# ═════════════════════════════════════════════════════════════════════

async def main(suite: str, routing_mode: str = "real", verbose: bool = False):
    if suite == "all":
        targets = SUITES
    elif suite not in SUITES:
        print(f"Unknown suite '{suite}'. Available: {SUITES}")
        return
    else:
        targets = [suite]

    suite_reports = {}

    for target in targets:
        filename = SUITE_FILE_MAP.get(target, f"{target}_cases.json")
        path = os.path.join(CASE_DIR, filename)
        if not os.path.exists(path):
            print(f"Skip {target}: no case file at {path}")
            available = os.listdir(CASE_DIR) if os.path.isdir(CASE_DIR) else []
            if available:
                print(f"  Available: {sorted(available)}")
            continue

        data = load_json(path)
        cases = data.get("cases", [])
        print(f"\n{'='*60}")
        print(f"Suite: {target} ({len(cases)} cases)")
        print(f"  Backend: {BACKENDS.get(target, 'unknown')}")
        print(f"{'='*60}")

        if target == "routing":
            use_llm = (routing_mode == "real")
            results = await run_routing_suite(cases, use_llm=use_llm)
        elif target == "rag":
            results = run_rag_suite(cases)
        elif target == "complex":
            results = await run_complex_suite(cases)
        else:
            results = []
            for c in cases:
                results.append({
                    "case_id": c["case_id"], "category": c.get("category",""),
                    "runnable": c.get("runnable", False),
                    "passed": None, "status": "PLANNED",
                    "failure_reason": "", "notes": c.get("description",""),
                })

        report = write_suite_report(target, results, len(cases))
        suite_reports[target] = report

        _print_stats(target, results)
        _print_failures(target, results, verbose=verbose)

    if len(suite_reports) > 1:
        write_summary_report(suite_reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="V2.7 Evaluation Suite Runner")
    parser.add_argument("--suite", default="", choices=SUITES + ["all"])
    parser.add_argument("--routing-mode", default="real", choices=["real", "regex"])
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    if not args.suite:
        print("V2.7 Evaluation Suite Runner\n")
        print("Available suites:")
        for s in SUITES:
            print(f"  --suite {s}")
        print(f"  --suite all")
        print(f"\nExample: python {__file__} --suite routing")
        sys.exit(0)
    asyncio.run(main(args.suite, routing_mode=args.routing_mode, verbose=args.verbose))
