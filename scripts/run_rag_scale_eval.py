"""RAG Scale-up Eval — compare metadata_keyword vs bm25 on 200-record corpus.

Usage:
  python scripts/run_rag_scale_eval.py
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.rag.retrievers import get_flight_retriever
from app.rag.answer_builder import build_rag_answer
from app.core.config import settings
from datetime import datetime, timezone


def run_eval(backend: str, index_path: str, cases: list[dict]) -> list[dict]:
    retriever = get_flight_retriever(index_path=index_path, backend=backend)
    results = []
    for case in cases:
        cid = case["case_id"]
        query = case["query"]
        t0 = time.perf_counter()
        chunks = retriever.search(query, top_k=3)
        rag_result = build_rag_answer(query, chunks)
        elapsed_ms = (time.perf_counter() - t0) * 1000

        answer = rag_result["answer"]
        sources = rag_result.get("sources", [])
        top_fn = sources[0]["flight_no"] if sources else None

        # Checks
        checks_passed = True
        check_details: list[str] = []

        if case.get("expect_found") is True:
            if not sources:
                checks_passed = False
                check_details.append("expected sources but got none")
            if case.get("expect_flight_no") and top_fn != case["expect_flight_no"]:
                checks_passed = False
                check_details.append(f"expected flight_no {case['expect_flight_no']}, got {top_fn}")
        elif case.get("expect_found") is False:
            if sources and "未找到" not in answer and "not found" not in answer.lower():
                # Allow "未找到" or "没有找到" answers
                pass
            # Not-found queries: main check is that flight_no is NOT dominant
            if top_fn and top_fn not in ("", None):
                checks_passed = False
                check_details.append(f"expected not_found but got flight_no={top_fn}")

        results.append({
            "case_id": cid,
            "query": query,
            "backend": backend,
            "top_flight_no": top_fn,
            "sources_count": len(sources),
            "answer_preview": answer[:150].replace("\n", " "),
            "latency_ms": round(elapsed_ms, 1),
            "checks_passed": checks_passed,
            "check_details": check_details,
        })
    return results


def main():
    scale_index = os.path.join(
        os.path.dirname(__file__), "..", "data", "rag_index", "flight_chunks_200.json"
    )
    if not os.path.exists(scale_index):
        print(f"ERROR: Scale index not found: {scale_index}")
        print("Run: python scripts/build_rag_scale_index.py")
        sys.exit(1)

    cases_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "eval", "rag_scale_cases.json"
    )
    with open(cases_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    cases = data["cases"]

    # ── Sanity: load index and verify structure ──
    with open(scale_index, "r", encoding="utf-8") as f:
        index_chunks = json.load(f)
    index_fns = sorted({c.get("flight_no", "") for c in index_chunks if c.get("flight_no")})
    print(f"Index sanity check:")
    print(f"  chunk_count={len(index_chunks)}")
    print(f"  flight_count={len(index_fns)}")
    print(f"  flight_no range: {index_fns[0] if index_fns else 'N/A'} .. {index_fns[-1] if index_fns else 'N/A'}")

    if len(index_chunks) < 200:
        print(f"ERROR: scale index incomplete: expected 200 chunks, got {len(index_chunks)}")
        print(f"Run: python scripts/build_rag_scale_index.py")
        sys.exit(1)

    # ── Sanity: verify eval explicit flight_nos exist ──
    index_fn_set = set(index_fns)
    missing_fns: list[str] = []
    for case in cases:
        fn = case.get("expect_flight_no")
        if fn and fn not in index_fn_set:
            missing_fns.append(fn)
    if missing_fns:
        print(f"ERROR: eval cases reference missing flight_nos: {sorted(set(missing_fns))}")
        print(f"These flights do not exist in the 200-record index.")
        print(f"Run: python scripts/generate_rag_scale_sources.py && python scripts/build_rag_scale_index.py")
        sys.exit(1)

    print(f"  All {len(cases)} eval cases validated against index")
    print(f"RAG Scale Eval: {len(cases)} cases on 200-record index")
    print(f"  Config default backend: {settings.RAG_RETRIEVER_BACKEND}")
    print(f"{'='*60}")

    all_results: list[dict] = []

    for backend in ("metadata_keyword", "bm25"):
        print(f"\n--- Backend: {backend} ---")
        results = run_eval(backend, scale_index, cases)
        passed = sum(1 for r in results if r["checks_passed"])
        print(f"  Passed: {passed}/{len(results)}")
        for r in results:
            status = "PASS" if r["checks_passed"] else "FAIL"
            print(f"  [{status}] {r['case_id']}: {r['query'][:50]} -> "
                  f"fn={r['top_flight_no']} src={r['sources_count']} "
                  f"{r['latency_ms']:.1f}ms")
            for d in r["check_details"]:
                print(f"         {d}")
        all_results.extend(results)

    # Summary per backend
    meta = [r for r in all_results if r["backend"] == "metadata_keyword"]
    bm25 = [r for r in all_results if r["backend"] == "bm25"]
    meta_passed = sum(1 for r in meta if r["checks_passed"])
    bm25_passed = sum(1 for r in bm25 if r["checks_passed"])

    # Latency
    meta_lat = [r["latency_ms"] for r in meta]
    bm25_lat = [r["latency_ms"] for r in bm25]
    meta_avg = sum(meta_lat) / len(meta_lat) if meta_lat else 0
    bm25_avg = sum(bm25_lat) / len(bm25_lat) if bm25_lat else 0

    # Exact flight hit rate
    exact_cases = [c for c in cases if c.get("expect_flight_no")]
    meta_exact = sum(
        1 for r in meta if r["case_id"] in {c["case_id"] for c in exact_cases}
        and r["top_flight_no"] == next(
            c["expect_flight_no"] for c in exact_cases if c["case_id"] == r["case_id"]
        )
    )
    bm25_exact = sum(
        1 for r in bm25 if r["case_id"] in {c["case_id"] for c in exact_cases}
        and r["top_flight_no"] == next(
            c["expect_flight_no"] for c in exact_cases if c["case_id"] == r["case_id"]
        )
    )

    # Not-found pass rate
    nf_cases = [c for c in cases if c.get("expect_found") is False]
    meta_nf = sum(
        1 for r in meta if r["case_id"] in {c["case_id"] for c in nf_cases}
        and r["checks_passed"]
    )
    bm25_nf = sum(
        1 for r in bm25 if r["case_id"] in {c["case_id"] for c in nf_cases}
        and r["checks_passed"]
    )

    print(f"\n{'='*60}")
    print(f"Summary:")
    print(f"  metadata_keyword: {meta_passed}/{len(meta)}  avg={meta_avg:.1f}ms  "
          f"exact_hit={meta_exact}/{len(exact_cases)}  nf_pass={meta_nf}/{len(nf_cases)}")
    print(f"  bm25:             {bm25_passed}/{len(bm25)}  avg={bm25_avg:.1f}ms  "
          f"exact_hit={bm25_exact}/{len(exact_cases)}  nf_pass={bm25_nf}/{len(nf_cases)}")

    # Report
    report = {
        "dataset": "rag_scale_eval",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "RAG_RETRIEVER_BACKEND": settings.RAG_RETRIEVER_BACKEND,
            "index": "flight_chunks_200.json",
        },
        "summary": {
            "total_cases": len(cases),
            "metadata_keyword": {
                "passed": meta_passed, "total": len(meta),
                "avg_latency_ms": round(meta_avg, 1),
                "exact_flight_hit_rate": f"{meta_exact}/{len(exact_cases)}",
                "not_found_pass_rate": f"{meta_nf}/{len(nf_cases)}",
            },
            "bm25": {
                "passed": bm25_passed, "total": len(bm25),
                "avg_latency_ms": round(bm25_avg, 1),
                "exact_flight_hit_rate": f"{bm25_exact}/{len(exact_cases)}",
                "not_found_pass_rate": f"{bm25_nf}/{len(nf_cases)}",
            },
            "index_size": "200 records",
            "chunk_count": "~200 chunks",
        },
        "cases": all_results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "rag_scale_eval_report.json")
    md_path = os.path.join(report_dir, "rag_scale_eval_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# RAG Scale Eval Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write("## Summary\n\n")
        f.write("| Metric | metadata_keyword | bm25 |\n")
        f.write("|---|---|---|\n")
        f.write(f"| Passed | {meta_passed}/{len(meta)} | {bm25_passed}/{len(bm25)} |\n")
        f.write(f"| Avg Latency | {meta_avg:.1f}ms | {bm25_avg:.1f}ms |\n")
        f.write(f"| Exact Flight Hit | {meta_exact}/{len(exact_cases)} | {bm25_exact}/{len(exact_cases)} |\n")
        f.write(f"| Not Found Pass | {meta_nf}/{len(nf_cases)} | {bm25_nf}/{len(nf_cases)} |\n\n")
        f.write("## Cases\n\n")
        for r in all_results:
            f.write(f"- [{r['backend']}] {r['case_id']}: {r['query'][:60]} -> "
                    f"fn={r['top_flight_no']} {'PASS' if r['checks_passed'] else 'FAIL'}\n")
    print(f"\nReport: {json_path}")
    print(f"Report: {md_path}")


if __name__ == "__main__":
    main()
