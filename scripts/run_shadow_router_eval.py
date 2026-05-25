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
from collections import Counter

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

        # ── Extract all shadow fields ──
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

        # ── Diagnostic fields ──
        diag_enabled_val = last.get("shadow_enabled_config_value", False)
        diag_timeout_val = last.get("shadow_timeout_ms_config_value", 0)
        diag_disabled_reason = last.get("shadow_disabled_reason")
        diag_call_attempted = last.get("shadow_call_attempted", False)
        diag_router_backend = last.get("shadow_router_backend")
        diag_shadow_latency = last.get("shadow_latency_ms")

        # ── Safety diagnosis ──
        diag_real_is_write = last.get("shadow_real_is_write_action", False)
        diag_shadow_is_write = last.get("shadow_decision_is_write_action")
        diag_real_req_confirm = last.get("shadow_real_requires_confirmation", False)
        diag_shadow_req_confirm = last.get("shadow_decision_requires_confirmation")
        diag_real_pending = last.get("shadow_real_pending_action_exists", False)
        diag_shadow_missing = last.get("shadow_decision_missing_fields")
        diag_safety_reason = last.get("shadow_safety_reason")
        diag_compat_reason = last.get("shadow_compatibility_reason")

        # ── Build error reason for Shadow=None/None rows ──
        error_reason = None
        if shadow_route is None and shadow_wf is None:
            if not diag_call_attempted:
                error_reason = f"call_not_attempted (disabled_reason={diag_disabled_reason})"
            elif shadow_error:
                error_reason = f"shadow_error={shadow_error} (backend={diag_router_backend})"
            elif shadow_error is None and diag_call_attempted:
                error_reason = f"no_decision_returned (backend={diag_router_backend})"
            else:
                error_reason = "unknown"

        results.append({
            "case_id": cid,
            "description": case["description"],
            "message": case["messages"][-1][:200],
            "turns": len(all_results),
            "real_route": real_route,
            "real_workflow": real_wf,
            "shadow_enabled": shadow_enabled,
            "shadow_route": shadow_route,
            "shadow_workflow": shadow_wf,
            "shadow_confidence": shadow_conf,
            "shadow_agreement": shadow_agree,
            "shadow_mismatch_type": shadow_mismatch,
            "shadow_error": shadow_error,
            "error_reason": error_reason,
            "trace_id": trace_id,
            "answer_preview": answer,
            "latency_ms": elapsed,
            # ── Diagnostic fields ──
            "shadow_enabled_config_value": diag_enabled_val,
            "shadow_timeout_ms_config_value": diag_timeout_val,
            "shadow_disabled_reason": diag_disabled_reason,
            "shadow_call_attempted": diag_call_attempted,
            "shadow_router_backend": diag_router_backend,
            "shadow_latency_ms": diag_shadow_latency,
            # ── Safety mismatch diagnosis ──
            "real_is_write_action": diag_real_is_write,
            "shadow_is_write_action": diag_shadow_is_write,
            "real_requires_confirmation": diag_real_req_confirm,
            "shadow_requires_confirmation": diag_shadow_req_confirm,
            "real_pending_action_exists": diag_real_pending,
            "shadow_missing_fields": diag_shadow_missing,
            "safety_reason": diag_safety_reason,
            "compatibility_reason": diag_compat_reason,
        })

        # ── Console output per case ──
        agree_str = "agree" if shadow_agree else ("MISMATCH" if shadow_agree is False else "N/A")
        backend_str = f"  backend={diag_router_backend}" if diag_router_backend else ""
        print(f"  [{cid}] real={real_route}/{real_wf}  shadow={shadow_route}/{shadow_wf}  "
              f"agree={agree_str}  trace={trace_id}{backend_str}")
        if shadow_error:
            print(f"         shadow_error: {shadow_error}  (call_attempted={diag_call_attempted})")
        if error_reason:
            print(f"         error_reason: {error_reason}")
        if shadow_mismatch:
            print(f"         mismatch_type: {shadow_mismatch}")
        if shadow_mismatch == "safety_mismatch":
            print(f"         safety_reason: {diag_safety_reason}")
        if diag_compat_reason and shadow_agree is True:
            print(f"         compatibility: {diag_compat_reason}")

    # ═══════════════════════════════════════════════════════════════════════
    # Summary metrics
    # ═══════════════════════════════════════════════════════════════════════
    total = len(results)

    # Shadow success / error
    shadow_success = sum(1 for r in results if r["shadow_enabled"] and r["shadow_route"] is not None)
    shadow_error_count = sum(1 for r in results if r["shadow_error"])
    disabled_count = sum(1 for r in results if r["shadow_disabled_reason"] is not None
                         or (not r["shadow_call_attempted"]))
    timeout_count = sum(1 for r in results if r["shadow_error"] == "timeout")
    exception_count = sum(1 for r in results
                          if r["shadow_error"] and r["shadow_error"] not in ("timeout", "disabled", None))

    # Backend breakdown
    backend_counter = Counter(r.get("shadow_router_backend") for r in results)
    fast_rule_count = backend_counter.get("fast_rule", 0)
    llm_count = backend_counter.get("llm", 0)
    fallback_count = backend_counter.get("regex_fallback", 0)

    # Agreement / mismatch
    agree_count = sum(1 for r in results if r["shadow_agreement"] is True)
    route_mismatch_count = sum(1 for r in results if r["shadow_mismatch_type"] == "route_mismatch")
    safety_mismatch_count = sum(1 for r in results if r["shadow_mismatch_type"] == "safety_mismatch")
    workflow_mismatch_count = sum(1 for r in results if r["shadow_mismatch_type"] == "workflow_mismatch")

    # Latency stats
    latencies = [r["shadow_latency_ms"] for r in results if r["shadow_latency_ms"] is not None]
    avg_latency = sum(latencies) / len(latencies) if latencies else 0
    p95_latency = sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0

    print(f"\n{'='*60}")
    print(f"Total: {total}")
    print(f"Shadow OK: {shadow_success} | Shadow Errors: {shadow_error_count}")
    print(f"  disabled: {disabled_count} | timeout: {timeout_count} | exception: {exception_count}")
    print(f"Backends: llm={llm_count} | regex_fallback={fallback_count} | fast_rule={fast_rule_count}")
    print(f"Agreement: {agree_count} | Route mismatch: {route_mismatch_count}")
    print(f"Workflow mismatch: {workflow_mismatch_count} | Safety mismatch: {safety_mismatch_count}")

    # Count false positive safety mismatches (action_prepare cases)
    fp_safety = sum(
        1 for r in results
        if r["shadow_mismatch_type"] == "safety_mismatch"
        and r.get("compatibility_reason")
    )
    if fp_safety:
        print(f"  (of which {fp_safety} have compatibility_reason — possible false positives)")

    print(f"Latency: avg={avg_latency:.1f}ms | p95={p95_latency:.1f}ms")

    # ═══════════════════════════════════════════════════════════════════════
    # Report JSON
    # ═══════════════════════════════════════════════════════════════════════
    report = {
        "dataset": "shadow_router_eval",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "ROUTER_SHADOW_ENABLED": settings.ROUTER_SHADOW_ENABLED,
            "ROUTER_SHADOW_TIMEOUT_MS": settings.ROUTER_SHADOW_TIMEOUT_MS,
        },
        "summary": {
            "total": total,
            "shadow_success_count": shadow_success,
            "shadow_error_count": shadow_error_count,
            "disabled_count": disabled_count,
            "timeout_count": timeout_count,
            "exception_count": exception_count,
            "fast_rule_count": fast_rule_count,
            "llm_count": llm_count,
            "fallback_count": fallback_count,
            "agreement_count": agree_count,
            "route_mismatch_count": route_mismatch_count,
            "workflow_mismatch_count": workflow_mismatch_count,
            "safety_mismatch_count": safety_mismatch_count,
            "avg_shadow_latency_ms": round(avg_latency, 1),
            "p95_shadow_latency_ms": round(p95_latency, 1),
        },
        "cases": results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v2_7")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "shadow_router_report.json")
    md_path = os.path.join(report_dir, "shadow_router_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # ═══════════════════════════════════════════════════════════════════════
    # Markdown Report
    # ═══════════════════════════════════════════════════════════════════════
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Shadow Router Report\n\n")
        f.write(f"**Generated**: {report['generated_at']}\n\n")

        f.write("## Summary\n\n")
        f.write("| Metric | Value |\n|---|---|\n")
        f.write(f"| Total | {total} |\n")
        f.write(f"| Shadow Success | {shadow_success} |\n")
        f.write(f"| Shadow Errors | {shadow_error_count} |\n")
        f.write(f"| Disabled | {disabled_count} |\n")
        f.write(f"| Timeout | {timeout_count} |\n")
        f.write(f"| Exception | {exception_count} |\n")
        f.write(f"| Backend: LLM | {llm_count} |\n")
        f.write(f"| Backend: Regex Fallback | {fallback_count} |\n")
        f.write(f"| Backend: Fast Rule | {fast_rule_count} |\n")
        f.write(f"| Agreement | {agree_count} |\n")
        f.write(f"| Route Mismatch | {route_mismatch_count} |\n")
        f.write(f"| Workflow Mismatch | {workflow_mismatch_count} |\n")
        f.write(f"| Safety Mismatch | {safety_mismatch_count} |\n")
        f.write(f"| Avg Shadow Latency | {avg_latency:.1f}ms |\n")
        f.write(f"| P95 Shadow Latency | {p95_latency:.1f}ms |\n\n")

        f.write("## Cases\n\n")
        f.write("| Case | Message | Real | Shadow | Agree | Mismatch | "
                "Backend | Error | Error Reason | Compat | Trace |\n")
        f.write("|---|---|---|---|---|---|---|---|---|---|---|\n")
        for r in results:
            compat_short = (r.get("compatibility_reason") or "")[:40] if r.get("compatibility_reason") else "-"
            f.write(
                f"| {r['case_id']} | {r['message'][:40]} | "
                f"{r['real_route']}/{r['real_workflow']} | "
                f"{r['shadow_route']}/{r['shadow_workflow']} | "
                f"{r['shadow_agreement']} | {r['shadow_mismatch_type'] or '-'} | "
                f"{r['shadow_router_backend'] or '-'} | "
                f"{r['shadow_error'] or '-'} | "
                f"{r['error_reason'] or '-'} | "
                f"{compat_short} | "
                f"{r['trace_id']} |\n"
            )

        # Safety mismatch detail section
        safety_cases = [r for r in results if r["shadow_mismatch_type"] == "safety_mismatch"]
        if safety_cases:
            f.write("\n## Safety Mismatch Details\n\n")
            for r in safety_cases:
                f.write(f"### {r['case_id']} — {r['description']}\n\n")
                f.write(f"- **Message**: {r['message']}\n")
                f.write(f"- **Shadow Route**: {r['shadow_route']}/{r['shadow_workflow']}\n")
                f.write(f"- **Real Route**: {r['real_route']}/{r['real_workflow']}\n")
                f.write(f"- **Safety Reason**: {r['safety_reason'] or 'N/A'}\n")
                f.write(f"- **Real is_write**: {r['real_is_write_action']}  "
                        f"| **Shadow is_write**: {r['shadow_is_write_action']}\n")
                f.write(f"- **Real req_confirm**: {r['real_requires_confirmation']}  "
                        f"| **Shadow req_confirm**: {r['shadow_requires_confirmation']}\n")
                f.write(f"- **Real pending**: {r['real_pending_action_exists']}  "
                        f"| **Shadow missing_fields**: {r['shadow_missing_fields']}\n")
                f.write(f"- **Trace**: {r['trace_id']}\n\n")

    print(f"Report: {json_path}")
    print(f"Report: {md_path}")


if __name__ == "__main__":
    asyncio.run(run())
