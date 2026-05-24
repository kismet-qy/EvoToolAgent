"""RAG Eval — evaluate the offline flight knowledge RAG without calling /chat.

Usage:
  python scripts/run_rag_eval.py
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.rag.flight_retriever import search_flight_docs
from app.rag.answer_builder import build_rag_answer


def load_cases(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def run_rag_eval(cases_path: str):
    cases = load_cases(cases_path)
    passed, failed = 0, 0
    results: list[dict] = []

    print(f"RAG Eval: {len(cases)} cases")
    print(f"{'=' * 60}")

    for case in cases:
        cid = case["case_id"]
        query = case["query"]
        top_k = case.get("top_k", 3)
        t0 = time.perf_counter()

        chunks = search_flight_docs(query, top_k=top_k)
        result = build_rag_answer(query, chunks)
        elapsed = int((time.perf_counter() - t0) * 1000)

        failures: list[str] = []

        # Check: answer not empty
        if not result["answer"]:
            failures.append("answer is empty")

        # Check: expected_not_found
        if case.get("expected_not_found"):
            if result["retrieved_chunks"]:
                failures.append("expected not_found but got chunks")
        else:
            # Check: expected_has_answer
            if case.get("expected_has_answer") and not result["retrieved_chunks"]:
                failures.append("expected answer but no chunks retrieved")

            # Check: expected_flight_no
            expected_fn = case.get("expected_flight_no")
            if expected_fn:
                chunk_fns = {c.get("flight_no", "") for c in chunks}
                if expected_fn not in chunk_fns:
                    failures.append(f"expected flight_no {expected_fn} not in retrieved chunks")

            # Check: expected_exclusive_flight_no (zero cross-contamination)
            if case.get("expected_exclusive_flight_no") and expected_fn:
                wrong_fns = {c.get("flight_no", "") for c in chunks} - {expected_fn}
                if wrong_fns:
                    failures.append(
                        f"cross-contamination: expected only {expected_fn} but also got {sorted(wrong_fns)}"
                    )

            # Check: source required
            if case.get("expected_source_required"):
                if not result["sources"]:
                    failures.append("sources required but empty")
                else:
                    invalid_sources = [
                        s for s in result["sources"]
                        if not s.get("source_file") or not s.get("chunk_id")
                    ]
                    if invalid_sources:
                        failures.append(f"sources missing source_file/chunk_id: {invalid_sources}")

            # Check: answer_must_contain
            answer = result.get("answer", "")
            for kw in case.get("answer_must_contain", []):
                if kw not in answer:
                    failures.append(f"answer_must_contain: missing '{kw}'")

            # Check: answer_must_not_contain
            for kw in case.get("answer_must_not_contain", []):
                if kw in answer:
                    failures.append(f"answer_must_not_contain: found forbidden '{kw}'")

            # Check: expected_min_results
            min_r = case.get("expected_min_results")
            if min_r and len(chunks) < min_r:
                failures.append(f"expected_min_results: expected >= {min_r} but got {len(chunks)}")

        chunk_ids = [c.get("chunk_id", "?") for c in chunks]
        source_files = list({s.get("source_file", "?") for s in result["sources"]})

        answer = result.get("answer", "")
        validation = result.get("validation", {})
        reflection_applied = result.get("reflection_applied", False)
        reflection_reason = result.get("reflection_reason", [])

        # Add validation failures to case failures
        if not validation.get("passed", True):
            for issue in validation.get("issues", []):
                if issue not in failures:
                    failures.append(f"validation: {issue}")

        status = "PASS" if not failures else "FAIL"
        if status == "PASS":
            passed += 1
        else:
            failed += 1

        results.append({
            "case_id": cid,
            "category": case.get("category", ""),
            "query": query,
            "passed": status == "PASS",
            "status": status,
            "answer": answer,
            "answer_preview": answer[:160].replace("\n", " "),
            "failure_reason": "; ".join(failures) if failures else "",
            "failures": failures,
            "retrieved_chunk_ids": chunk_ids,
            "sources": source_files,
            "validation": validation,
            "reflection_applied": reflection_applied,
            "reflection_reason": reflection_reason,
            "latency_ms": elapsed,
        })

        answer_preview = answer[:120].replace("\n", " ")
        print(f"  [{status}] {cid} ({elapsed}ms)  chunks={chunk_ids}  src={source_files}")
        print(f"         answer: {answer_preview}...")
        if reflection_applied:
            print(f"         reflection: {reflection_reason}")
        for f in failures:
            print(f"         FAIL: {f}")

    total = len(cases)
    print(f"\n{'=' * 60}")
    print(f"RAG Eval complete: {passed}/{total} passed ({100*passed/total:.1f}%)" if total else "No cases")

    # Write report
    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports")
    os.makedirs(report_dir, exist_ok=True)
    from datetime import datetime, timezone

    report = {
        "dataset": "rag_eval",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "pass_rate": round(passed / total * 100, 1) if total > 0 else 0.0,
        },
        "cases": results,
    }

    json_path = os.path.join(report_dir, "rag_eval_report.json")
    md_path = os.path.join(report_dir, "rag_eval_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\nRAG eval report: {json_path}")
    print(f"RAG eval report: {md_path}")
    # MD report is lightweight — just a table
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(f"# RAG Eval Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write(f"## Summary\n\n")
        f.write(f"| Metric | Value |\n|---|---|\n")
        f.write(f"| Total | {total} |\n")
        f.write(f"| Passed | {passed} |\n")
        f.write(f"| Failed | {failed} |\n")
        f.write(f"| Pass Rate | {report['summary']['pass_rate']}% |\n\n")
        f.write(f"## Cases\n\n")
        f.write(f"*Answer 列为预览。完整答案见下方 Detailed Answers。*\n\n")
        f.write(f"| # | Case | Query | Result | Answer | Chunks | Sources |\n")
        f.write(f"|---|---|---|---|---|---|---|\n")
        for i, r in enumerate(results, 1):
            preview = r.get('answer_preview', r.get('answer', '')[:120])
            preview = preview[:120].replace('\n', ' ').replace('|', '/')
            f.write(f"| {i} | {r['case_id']} | {r['query'][:30]} | {r['status']} | "
                    f"{preview} | "
                    f"{', '.join(r['retrieved_chunk_ids'][:2]) or '—'} | "
                    f"{', '.join(r['sources'][:2]) or '—'} |\n")

        # ── Detailed Answers (full answer per case) ──
        f.write(f"\n## Detailed Answers\n\n")
        for r in results:
            f.write(f"### {r['case_id']} — {r['query']}\n\n")
            f.write(f"**Status**: {r['status']}  ")
            if r.get('reflection_applied'):
                f.write(f"**Reflection**: {', '.join(r.get('reflection_reason', []))}  ")
            f.write(f"\n\n")
            full_answer = r.get('answer', '')
            f.write(f"{full_answer}\n\n")
            if r.get('failures'):
                f.write(f"**Failures**: {', '.join(r['failures'])}\n\n")
            f.write("---\n\n")
    print(f"Markdown report: {md_path}")

    return results


if __name__ == "__main__":
    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "rag_cases.json"
    )
    run_rag_eval(cases_path)
