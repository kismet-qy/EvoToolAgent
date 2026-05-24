"""Shadow Router Eval — observe LLM Router decisions alongside real /chat.

Usage:
  python scripts/run_shadow_router_eval.py

Requires ROUTER_SHADOW_ENABLED=true in .env or environment.
"""

import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.agent.airline_runtime import AirlineCustomerServiceRuntime
from app.storage.database import async_session
from app.storage.seed import seed_database
from app.core.config import settings
from datetime import datetime, timezone

CASES = [
    {"case_id": "sha_001", "messages": ["MU201 有餐食吗"], "description": "RAG-only query"},
    {"case_id": "sha_002", "messages": ["查一下 order_001"], "description": "Business order query"},
    {"case_id": "sha_003", "messages": ["查一下 order_001 的航班"], "description": "Business flight query"},
    {"case_id": "sha_004", "messages": ["你好"], "description": "General chat"},
    {"case_id": "sha_005", "messages": ["帮我把 order_001 换到 14A"], "description": "Seat change (pending)"},
    {"case_id": "sha_006", "messages": ["帮我把 order_001 换到 14A", "确认"], "description": "Seat change (executed)"},
    {"case_id": "sha_007", "messages": ["order_001 现在退票能退多少钱"], "description": "Refund inquiry only"},
    {"case_id": "sha_008", "messages": ["这趟航班能带多少行李"], "description": "Demonstrative without context"},
    {"case_id": "sha_009", "messages": ["帮我取消 order_001"], "description": "Cancel (pending)"},
    {"case_id": "sha_010", "messages": ["哪些航班可以升舱到商务舱"], "description": "List RAG query"},
    {"case_id": "sha_011", "messages": ["order_001 在哪"], "description": "Location query"},
    {"case_id": "sha_012", "messages": ["商务舱和高级经济舱有什么区别"], "description": "Policy question"},
    {"case_id": "sha_013", "messages": ["查一下 order_001", "order_001 有餐食吗"], "description": "Multi-turn: order then RAG-like"},
    {"case_id": "sha_014", "messages": ["我不是要退票，只想知道能退多少钱"], "description": "Safety negation"},
    {"case_id": "sha_015", "messages": ["我要退票"], "description": "Write intent without order"},
]


async def run():
    if not settings.ROUTER_SHADOW_ENABLED:
        print("ERROR: ROUTER_SHADOW_ENABLED is false. Set it to true in .env.")
        sys.exit(1)

    print(f"Shadow Router Eval: {len(CASES)} cases")
    print(f"  ROUTER_SHADOW_TIMEOUT_MS: {settings.ROUTER_SHADOW_TIMEOUT_MS}")
    print(f"{'='*60}")

    runtime = AirlineCustomerServiceRuntime()
    results = []

    for case in CASES:
        cid = case["case_id"]
        session_id = f"shadow_{cid}"
        all_results = []
        t0 = time.perf_counter()

        try:
            async with async_session() as db:
                await seed_database(db, "success_active_refundable")
        except Exception:
            pass

        for i, msg in enumerate(case["messages"]):
            try:
                result = await runtime.handle_message(
                    msg,
                    session_state={
                        "session_id": session_id, "user_id": "user_001",
                        "_skip_auto_seed": True,
                    },
                )
                all_results.append(result)
            except Exception as e:
                all_results.append({"answer": f"error: {e}", "shadow_router_enabled": False})

        elapsed = int((time.perf_counter() - t0) * 1000)

        last = all_results[-1] if all_results else {}
        shadow_enabled = last.get("shadow_router_enabled", False)
        shadow_route = last.get("shadow_route")
        shadow_wf = last.get("shadow_workflow")
        shadow_conf = last.get("shadow_confidence")
        shadow_agree = last.get("shadow_agreement")
        shadow_mismatch = last.get("shadow_mismatch_type")
        shadow_error = last.get("shadow_error")
        real_route = last.get("route", "?")
        real_wf = last.get("workflow", "?")
        trace_id = last.get("trace_id", "")
        answer = last.get("answer", "")[:120].replace("\n", " ")

        results.append({
            "case_id": cid,
            "description": case["description"],
            "turns": len(all_results),
            "shadow_enabled": shadow_enabled,
            "real_route": real_route,
            "real_workflow": real_wf,
            "shadow_route": shadow_route,
            "shadow_workflow": shadow_wf,
            "shadow_confidence": shadow_conf,
            "shadow_agreement": shadow_agree,
            "shadow_mismatch_type": shadow_mismatch,
            "shadow_error": shadow_error,
            "trace_id": trace_id,
            "answer_preview": answer,
            "latency_ms": elapsed,
        })

        agree_str = "agree" if shadow_agree else ("mismatch" if shadow_agree is False else "N/A")
        print(f"  [{cid}] real={real_route}/{real_wf}  shadow={shadow_route}/{shadow_wf}  "
              f"agree={agree_str}  trace={trace_id}")
        if shadow_error:
            print(f"         shadow_error: {shadow_error}")

    total = len(results)
    shadow_ok = sum(1 for r in results if r["shadow_enabled"] and r["shadow_route"] is not None)
    shadow_err = sum(1 for r in results if r.get("shadow_error"))
    agree = sum(1 for r in results if r["shadow_agreement"] is True)
    route_mismatch = sum(1 for r in results if r["shadow_mismatch_type"] == "route_mismatch")
    safety_mismatch = sum(1 for r in results if r["shadow_mismatch_type"] == "safety_mismatch")

    print(f"\n{'='*60}")
    print(f"Shadow: {shadow_ok}/{total} OK | Errors: {shadow_err}")
    print(f"Agreement: {agree}/{shadow_ok} | Route mismatch: {route_mismatch} | Safety: {safety_mismatch}")

    report = {
        "dataset": "shadow_router_eval",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "ROUTER_SHADOW_ENABLED": settings.ROUTER_SHADOW_ENABLED,
            "ROUTER_SHADOW_TIMEOUT_MS": settings.ROUTER_SHADOW_TIMEOUT_MS,
        },
        "summary": {
            "total": total, "shadow_ok": shadow_ok, "shadow_errors": shadow_err,
            "agreement_count": agree, "route_mismatch_count": route_mismatch,
            "workflow_mismatch_count": 0, "safety_mismatch_count": safety_mismatch,
        },
        "cases": results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v2_7")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "shadow_router_report.json")
    md_path = os.path.join(report_dir, "shadow_router_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Shadow Router Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")
        f.write("## Summary\n\n")
        f.write(f"| Metric | Value |\n|---|---|\n")
        f.write(f"| Total | {total} |\n")
        f.write(f"| Shadow OK | {shadow_ok} |\n")
        f.write(f"| Shadow Errors | {shadow_err} |\n")
        f.write(f"| Agreement | {agree} |\n")
        f.write(f"| Route Mismatch | {route_mismatch} |\n")
        f.write(f"| Safety Mismatch | {safety_mismatch} |\n\n")
        f.write("## Cases\n\n")
        f.write("| Case | Real | Shadow | Agree | Mismatch | Trace |\n")
        f.write("|---|---|---|---|---|---|\n")
        for r in results:
            f.write(f"| {r['case_id']} | {r['real_route']}/{r['real_workflow']} | "
                    f"{r['shadow_route']}/{r['shadow_workflow']} | {r['shadow_agreement']} | "
                    f"{r['shadow_mismatch_type'] or '-'} | {r['trace_id']} |\n")
    print(f"Report: {json_path}")
    print(f"Report: {md_path}")


if __name__ == "__main__":
    asyncio.run(run())
