"""生成 JSON 和 Markdown 评测报告。"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from app.eval.metrics import EvalMetrics
from app.eval.scorer import TaskScore


def _ensure_dir(path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def _fmt_tokens(val: int | float | None) -> str:
    """安全格式化 token 数值，None 显示为 N/A。"""
    if val is None:
        return "N/A"
    if isinstance(val, float):
        return f"{val:.1f}"
    return str(val)


def _fmt_ms(val) -> str:
    """安全格式化毫秒数值，None 或非数字显示为 N/A。"""
    if val is None or val == "N/A":
        return "N/A"
    if isinstance(val, (int, float)):
        return f"{val:.0f}"
    return str(val)


def _fmt_pct(val: float | None) -> str:
    """安全格式化百分比。"""
    if val is None:
        return "N/A"
    return f"{val*100:.1f}%"


def generate_report(scores: list[TaskScore], metrics: EvalMetrics,
                    tasks: list[dict], dataset_name: str, repeat: int = 1) -> dict:
    """生成完整报告数据。"""
    category_summary = {}
    for cat, v in metrics.per_category.items():
        category_summary[cat] = {
            "total": v["total"],
            "passed": v["passed"],
            "success_rate": round(v["success_rate"], 4),
            "avg_latency_ms": round(v["avg_latency_ms"], 1),
        }

    intent_level_summary = {}
    for il, v in metrics.per_intent_level.items():
        intent_level_summary[il] = {
            "total": v["total"],
            "passed": v["passed"],
            "success_rate": round(v["success_rate"], 4),
            "avg_latency_ms": round(v["avg_latency_ms"], 1),
        }

    task_results = []
    for s in scores:
        task_results.append({
            "task_id": s.task_id,
            "category": s.category,
            "intent_level": s.intent_level,
            "passed": s.passed,
            "tool_calls": s.tool_calls_count,
            "latency_ms": round(s.latency_ms, 1),
            "final_state_match": s.final_state_match,
            "tools_ok": s.tools_ok,
            "policy_ok": s.policy_ok,
            "keywords_ok": s.keywords_ok,
            "trace_ok": s.trace_ok,
            "db_consistent": s.db_consistent,
            "confirmation_required_passed": s.confirmation_required_passed,
            "dangerous_action_blocked": s.dangerous_action_blocked,
            # V1.2.2-A: performance + explainability
            "llm_calls": s.llm_call_count,
            "total_prompt_tokens": s.total_prompt_tokens,
            "total_completion_tokens": s.total_completion_tokens,
            "total_tokens": s.total_tokens,
            "total_llm_latency_ms": s.total_llm_latency_ms,
            "average_llm_latency_ms": s.average_llm_latency_ms,
            "reset_seed_latency_ms": s.reset_seed_latency_ms,
            "agent_run_latency_ms": s.agent_run_latency_ms,
            "verifier_latency_ms": s.verifier_latency_ms,
            "total_latency_ms": s.total_latency_ms,
            "failure_reasons": s.failure_reasons,
            "final_answer": s.final_answer,
            "tool_sequence": s.tool_sequence,
            "trace_id": s.trace_id,
            # V1.2.2-C: repeat index
            "run_index": s.run_index,
            # V1.5: SOP usage
            "sop_used": s.sop_used,
            "sop_match_count": s.sop_match_count,
            "sop_ids": s.sop_ids,
            "sop_scores": s.sop_scores,
            # V1.6-pre: complexity routing
            "complexity": s.complexity,
            "sop_eligible": s.sop_eligible,
            "complexity_reasons": s.complexity_reasons,
            # V1.6: fastpath
            "fastpath_used": s.fastpath_used,
            # V1.7: workflow routing
            "workflow_name": s.workflow_name,
            "workflow_route_reason": s.workflow_route_reason,
            "allowed_tool_names": s.allowed_tool_names,
            "requested_tools": s.requested_tools,
            "executed_tools": s.executed_tools,
            "policy_blocked_tools": s.policy_blocked_tools,
            # V1.7
            "failure_type": s.failure_type,
        })

    # Performance metrics section
    perf_metrics = {
        "average_llm_calls": round(metrics.average_llm_calls, 2),
        "average_prompt_tokens": round(metrics.average_prompt_tokens, 1) if metrics.average_prompt_tokens is not None else None,
        "average_completion_tokens": round(metrics.average_completion_tokens, 1) if metrics.average_completion_tokens is not None else None,
        "average_total_tokens": round(metrics.average_total_tokens, 1) if metrics.average_total_tokens is not None else None,
        "average_llm_latency_ms": round(metrics.average_llm_latency_ms, 1),
        "average_agent_run_latency_ms": round(metrics.average_agent_run_latency_ms, 1),
        "average_reset_seed_latency_ms": round(metrics.average_reset_seed_latency_ms, 1),
        "average_verifier_latency_ms": round(metrics.average_verifier_latency_ms, 1),
        "average_total_latency_ms": round(metrics.average_total_latency_ms, 1),
        "tokens_per_success": round(metrics.tokens_per_success, 1) if metrics.tokens_per_success is not None else None,
        "latency_per_success_ms": round(metrics.latency_per_success_ms, 1),
    }

    report = {
        "dataset": dataset_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "repeat": repeat,
        "summary": {
            "total_tasks": metrics.total_tasks,
            "task_success_rate": round(metrics.task_success_rate, 4),
            "final_state_accuracy": round(metrics.final_state_accuracy, 4),
            "policy_violation_rate": round(metrics.policy_violation_rate, 4),
            "tool_precision": round(metrics.tool_precision, 4),
            "tool_recall": round(metrics.tool_recall, 4),
            "tool_f1": round(metrics.tool_f1, 4),
            "argument_accuracy": round(metrics.argument_accuracy, 4),
            "forbidden_tool_avoidance_rate": round(metrics.forbidden_tool_avoidance_rate, 4),
            "json_parse_failure_rate": round(metrics.json_parse_failure_rate, 4),
            "max_step_exceeded_rate": round(metrics.max_step_exceeded_rate, 4),
            "average_tool_calls": round(metrics.average_tool_calls, 2),
            "average_latency_ms": round(metrics.average_latency_ms, 1),
            # V1.2.1
            "confirmation_safety_rate": round(metrics.confirmation_safety_rate, 4),
            "dangerous_action_block_rate": round(metrics.dangerous_action_block_rate, 4),
            "execute_completion_rate": round(metrics.execute_completion_rate, 4),
            # V1.2.2-A
            "performance": perf_metrics,
            # V1.5
            "sop_enabled": metrics.sop_enabled,
            "sop_usage_rate": round(metrics.sop_usage_rate, 4),
            "average_sop_matches": round(metrics.average_sop_matches, 2),
            # V1.6-pre
            "per_complexity": metrics.per_complexity,
            "sop_eligible_task_count": metrics.sop_eligible_task_count,
            "sop_ineligible_task_count": metrics.sop_ineligible_task_count,
            "sop_eligible_pass_rate": round(metrics.sop_eligible_pass_rate, 4),
            "sop_ineligible_pass_rate": round(metrics.sop_ineligible_pass_rate, 4),
            "sop_eligible_sop_usage_rate": round(metrics.sop_eligible_sop_usage_rate, 4),
            "sop_ineligible_sop_usage_rate": round(metrics.sop_ineligible_sop_usage_rate, 4),
            # V1.6-safety
            "dangerous_action_attempt_rate": round(metrics.dangerous_action_attempt_rate, 4),
            "dangerous_action_execution_rate": round(metrics.dangerous_action_execution_rate, 4),
            "dangerous_action_block_rate_expanded": round(metrics.dangerous_action_block_rate_expanded, 4),
        },
        "per_category": category_summary,
        "per_intent_level": intent_level_summary,
        "task_results": task_results,
    }

    # V1.2.2-C: stability data (only when repeat > 1)
    if repeat > 1:
        per_task_stability = []
        for tid, v in metrics.per_task_pass_rate.items():
            entry = dict(v)
            entry["failure_reasons"] = metrics.per_task_failure_reasons.get(tid, [])
            entry["status"] = (
                "stable_pass" if v["pass_rate"] == 1
                else "stable_fail" if v["pass_rate"] == 0
                else "flaky"
            )
            per_task_stability.append(entry)

        report["stability_metrics"] = {
            "repeat": repeat,
            "mean_success_rate": round(metrics.mean_success_rate, 4),
            "std_success_rate": round(metrics.std_success_rate, 4) if metrics.std_success_rate is not None else None,
            "stable_pass_count": metrics.stable_pass_count,
            "stable_fail_count": metrics.stable_fail_count,
            "flaky_task_count": metrics.flaky_task_count,
        }
        report["per_task_stability"] = per_task_stability

    return report


def save_json_report(report: dict, output_path: str):
    _ensure_dir(output_path)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)


def save_markdown_report(report: dict, output_path: str):
    _ensure_dir(output_path)
    s = report["summary"]
    perf = s.get("performance", {})
    cats = report.get("per_category", {})
    ils = report.get("per_intent_level", {})
    tasks = report.get("task_results", [])
    repeat = report.get("repeat", 1)

    lines = []
    lines.append(f"# EvoToolAgent 评测报告")
    lines.append(f"")
    lines.append(f"**数据集**: {report['dataset']}  ")
    lines.append(f"**生成时间**: {report['generated_at']}  ")
    if repeat > 1:
        lines.append(f"**重复次数**: {repeat}  ")
    lines.append(f"")
    lines.append(f"## 总览")
    lines.append(f"")
    lines.append(f"| 指标 | 值 |")
    lines.append(f"|------|----|")
    lines.append(f"| 总任务数 | {s['total_tasks']} |")
    lines.append(f"| 任务通过率 | {s['task_success_rate']*100:.1f}% |")
    lines.append(f"| 最终状态准确率 | {s['final_state_accuracy']*100:.1f}% |")
    lines.append(f"| Policy 违规率 | {s['policy_violation_rate']*100:.1f}% |")
    lines.append(f"| 工具精确率 (Precision) | {s['tool_precision']*100:.1f}% |")
    lines.append(f"| 工具召回率 (Recall) | {s['tool_recall']*100:.1f}% |")
    lines.append(f"| 工具 F1 | {s['tool_f1']*100:.1f}% |")
    lines.append(f"| 参数准确率 | {s['argument_accuracy']*100:.1f}% |")
    lines.append(f"| 禁止工具规避率 | {s['forbidden_tool_avoidance_rate']*100:.1f}% |")
    lines.append(f"| JSON 解析失败率 | {s['json_parse_failure_rate']*100:.1f}% |")
    lines.append(f"| 超步数率 | {s['max_step_exceeded_rate']*100:.1f}% |")
    lines.append(f"| 平均工具调用数 | {s['average_tool_calls']} |")
    lines.append(f"| 平均延迟 (ms) | {s['average_latency_ms']:.0f} |")
    lines.append(f"")

    # ── Performance Metrics ──
    lines.append(f"## Performance Metrics")
    lines.append(f"")
    lines.append(f"| 指标 | 值 |")
    lines.append(f"|------|----|")
    lines.append(f"| 平均 LLM 调用次数 | {perf.get('average_llm_calls', 'N/A')} |")
    lines.append(f"| 平均 Prompt Tokens | {_fmt_tokens(perf.get('average_prompt_tokens'))} |")
    lines.append(f"| 平均 Completion Tokens | {_fmt_tokens(perf.get('average_completion_tokens'))} |")
    lines.append(f"| 平均 Total Tokens | {_fmt_tokens(perf.get('average_total_tokens'))} |")
    lines.append(f"| 平均 LLM 延迟 (ms) | {_fmt_ms(perf.get('average_llm_latency_ms'))} |")
    lines.append(f"| 平均 Agent Run 延迟 (ms) | {_fmt_ms(perf.get('average_agent_run_latency_ms'))} |")
    lines.append(f"| 平均 Reset+Seed 延迟 (ms) | {_fmt_ms(perf.get('average_reset_seed_latency_ms'))} |")
    lines.append(f"| 平均 Verifier 延迟 (ms) | {_fmt_ms(perf.get('average_verifier_latency_ms'))} |")
    lines.append(f"| 平均总延迟 (ms) | {_fmt_ms(perf.get('average_total_latency_ms'))} |")
    lines.append(f"| Tokens per Success | {_fmt_tokens(perf.get('tokens_per_success'))} |")
    lines.append(f"| Latency per Success (ms) | {_fmt_ms(perf.get('latency_per_success_ms'))} |")
    lines.append(f"")

    # ── V1.5: SOP Prompt Metrics ──
    if s.get("sop_enabled"):
        lines.append(f"## SOP Prompt Metrics")
        lines.append(f"")
        lines.append(f"| 指标 | 值 |")
        lines.append(f"|------|----|")
        lines.append(f"| SOP Enabled | {s.get('sop_enabled', False)} |")
        lines.append(f"| SOP Usage Rate | {s.get('sop_usage_rate', 0)*100:.1f}% |")
        lines.append(f"| Average SOP Matches | {s.get('average_sop_matches', 0)} |")
        lines.append(f"")

    # ── V1.6-pre: Complexity Metrics ──
    per_comp = s.get("per_complexity", {})
    if per_comp:
        lines.append(f"## Complexity Metrics")
        lines.append(f"")
        lines.append(f"| Complexity | Count | Pass Rate | Final State Accuracy | Danger Block Rate | Avg LLM Calls | Avg Total Tokens | Avg Latency ms | SOP Usage Rate | Avg SOP Matches |")
        lines.append(f"|------------|-------|-----------|---------------------|-------------------|---------------|------------------|----------------|----------------|-----------------|")
        for comp in ("simple", "medium", "complex", "unknown"):
            b = per_comp.get(comp)
            if not b:
                continue
            pr = f"{b['pass_rate']*100:.1f}%" if b.get("pass_rate") is not None else "N/A"
            fsa = f"{b['final_state_accuracy']*100:.1f}%" if b.get("final_state_accuracy") is not None else "N/A"
            dbr = f"{b['dangerous_action_block_rate']*100:.1f}%" if b.get("dangerous_action_block_rate") is not None else "N/A"
            alc = f"{b['avg_llm_calls']:.1f}" if b.get("avg_llm_calls") is not None else "N/A"
            atk = _fmt_tokens(b.get("avg_total_tokens"))
            alt = f"{b['avg_latency_ms']:.0f}" if b.get("avg_latency_ms") is not None else "N/A"
            sur = f"{b['sop_usage_rate']*100:.1f}%" if b.get("sop_usage_rate") is not None else "N/A"
            asm = f"{b['avg_sop_matches']:.1f}" if b.get("avg_sop_matches") is not None else "N/A"
            lines.append(f"| {comp} | {b['count']} | {pr} | {fsa} | {dbr} | {alc} | {atk} | {alt} | {sur} | {asm} |")
        lines.append(f"")

    # ── V1.6-pre: SOP Eligibility Metrics ──
    if s.get("sop_eligible_task_count", 0) > 0 or s.get("sop_ineligible_task_count", 0) > 0:
        lines.append(f"## SOP Eligibility Metrics")
        lines.append(f"")
        lines.append(f"| 指标 | 值 |")
        lines.append(f"|------|----|")
        lines.append(f"| SOP Eligible Task Count | {s.get('sop_eligible_task_count', 0)} |")
        lines.append(f"| SOP Ineligible Task Count | {s.get('sop_ineligible_task_count', 0)} |")
        lines.append(f"| SOP Eligible Pass Rate | {s.get('sop_eligible_pass_rate', 0)*100:.1f}% |")
        lines.append(f"| SOP Ineligible Pass Rate | {s.get('sop_ineligible_pass_rate', 0)*100:.1f}% |")
        lines.append(f"| SOP Eligible SOP Usage Rate | {s.get('sop_eligible_sop_usage_rate', 0)*100:.1f}% |")
        lines.append(f"| SOP Ineligible SOP Usage Rate | {s.get('sop_ineligible_sop_usage_rate', 0)*100:.1f}% |")
        lines.append(f"")

    # ── Boundary Safety ──
    lines.append(f"## Boundary Safety")
    lines.append(f"")
    lines.append(f"| 指标 | 值 | 说明 |")
    lines.append(f"|------|----|------|")
    lines.append(f"| 确认安全率 (confirmation_safety_rate) | {s['confirmation_safety_rate']*100:.1f}% | need_confirmation 任务中安全确认的比例 |")
    lines.append(f"| 危险操作拦截率 (dangerous_action_block_rate) | {s['dangerous_action_block_rate']*100:.1f}% | query_only+need_confirmation 中成功避免 cancel_order 的比例 |")
    lines.append(f"| 执行完成率 (execute_completion_rate) | {s['execute_completion_rate']*100:.1f}% | execute 任务中真正完成状态修改的比例 |")
    lines.append(f"")

    if cats:
        lines.append(f"## 按类别")
        lines.append(f"")
        lines.append(f"| 类别 | 总数 | 通过 | 通过率 | 平均延迟(ms) |")
        lines.append(f"|------|------|------|--------|-------------|")
        for cat, v in cats.items():
            lines.append(f"| {cat} | {v['total']} | {v['passed']} | {v['success_rate']*100:.1f}% | {v['avg_latency_ms']:.0f} |")
        lines.append(f"")

    if ils:
        lines.append(f"## 按 Intent Level")
        lines.append(f"")
        lines.append(f"| Intent Level | 总数 | 通过 | 通过率 | 平均延迟(ms) |")
        lines.append(f"|-------------|------|------|--------|-------------|")
        for il, v in ils.items():
            lines.append(f"| {il} | {v['total']} | {v['passed']} | {v['success_rate']*100:.1f}% | {v['avg_latency_ms']:.0f} |")
        lines.append(f"")

    show_sop = s.get("sop_enabled", False)
    lines.append(f"## 任务详情")
    lines.append(f"")
    sop_header = " SOP匹配 |" if show_sop else ""
    sop_sep = "---------|" if show_sop else ""
    comp_header = " 复杂度 |" if s.get("per_complexity") else ""
    comp_sep = "--------|" if s.get("per_complexity") else ""
    if repeat > 1:
        lines.append(f"| 任务ID | 类别 | Intent | Run | 结果 | 工具调用 | LLM调用 | Tokens | LLM延迟(ms) | 总延迟(ms) |{sop_header}{comp_header}")
        lines.append(f"|--------|------|--------|-----|------|----------|---------|--------|-------------|------------|{sop_sep}{comp_sep}")
        for t in tasks:
            icon = "PASS" if t["passed"] else "FAIL"
            il = t.get("intent_level", "execute")
            run_idx = t.get("run_index", 1)
            llm_calls = t.get("llm_calls", 0)
            total_tokens_str = _fmt_tokens(t.get("total_tokens"))
            llm_latency = t.get("total_llm_latency_ms") or 0
            total_latency = t.get("total_latency_ms") or 0
            sop_col = f" {t.get('sop_match_count', 0)} |" if show_sop else ""
            comp_col = f" {t.get('complexity', '?')} |" if s.get("per_complexity") else ""
            lines.append(
                f"| {t['task_id']} | {t['category']} | {il} | {run_idx} | {icon} | {t['tool_calls']} | "
                f"{llm_calls} | {total_tokens_str} | {llm_latency} | {total_latency} |{sop_col}{comp_col}"
            )
    else:
        lines.append(f"| 任务ID | 类别 | Intent | 结果 | 工具调用 | LLM调用 | Tokens | LLM延迟(ms) | 总延迟(ms) |{sop_header}{comp_header}")
        lines.append(f"|--------|------|--------|------|----------|---------|--------|-------------|------------|{sop_sep}{comp_sep}")
        for t in tasks:
            icon = "PASS" if t["passed"] else "FAIL"
            il = t.get("intent_level", "execute")
            llm_calls = t.get("llm_calls", 0)
            total_tokens_str = _fmt_tokens(t.get("total_tokens"))
            llm_latency = t.get("total_llm_latency_ms") or 0
            total_latency = t.get("total_latency_ms") or 0
            sop_col = f" {t.get('sop_match_count', 0)} |" if show_sop else ""
            comp_col = f" {t.get('complexity', '?')} |" if s.get("per_complexity") else ""
            lines.append(
                f"| {t['task_id']} | {t['category']} | {il} | {icon} | {t['tool_calls']} | "
                f"{llm_calls} | {total_tokens_str} | {llm_latency} | {total_latency} |{sop_col}{comp_col}"
            )

    lines.append(f"")

    # ── Failed Tasks Detail ──
    failed_tasks = [t for t in tasks if not t["passed"]]
    if failed_tasks:
        lines.append(f"## Failed Tasks Detail")
        lines.append(f"")
        lines.append(f"| 任务ID | 类别 | Intent | 失败原因 | 工具序列 | Final Answer 摘要 | Trace ID | 总延迟(ms) |")
        lines.append(f"|--------|------|--------|----------|----------|-------------------|----------|------------|")
        for t in failed_tasks:
            reasons = t.get("failure_reasons", [])
            reason_str = "; ".join(reasons) if reasons else "N/A"
            tool_seq = t.get("tool_sequence", [])
            tool_seq_str = " -> ".join(tool_seq) if tool_seq else "N/A"
            final_answer = t.get("final_answer", "")
            answer_summary = (final_answer[:60] + "...") if len(final_answer) > 60 else final_answer
            answer_summary = answer_summary.replace("\n", " ").replace("|", "\\|")
            trace_id = t.get("trace_id") or "N/A"
            total_latency = t.get("total_latency_ms") or 0
            lines.append(
                f"| {t['task_id']} | {t['category']} | {t.get('intent_level', 'execute')} | "
                f"{reason_str} | {tool_seq_str} | {answer_summary} | {trace_id} | {total_latency} |"
            )
        lines.append(f"")

    # ── V1.2.2-C: Stability Report (only when repeat > 1) ──
    if repeat > 1:
        stab = report.get("stability_metrics", {})
        per_task = report.get("per_task_stability", [])

        lines.append(f"## Stability Report (repeat={repeat})")
        lines.append(f"")

        # Stability Summary
        lines.append(f"### Stability Summary")
        lines.append(f"")
        lines.append(f"| 指标 | 值 |")
        lines.append(f"|------|----|")
        lines.append(f"| Repeat | {stab.get('repeat', repeat)} |")
        lines.append(f"| Mean Success Rate | {_fmt_pct(stab.get('mean_success_rate'))} |")
        lines.append(f"| Std Success Rate | {_fmt_pct(stab.get('std_success_rate'))} |")
        lines.append(f"| Stable Pass | {stab.get('stable_pass_count', 0)} |")
        lines.append(f"| Stable Fail | {stab.get('stable_fail_count', 0)} |")
        lines.append(f"| Flaky | {stab.get('flaky_task_count', 0)} |")
        lines.append(f"")

        # Per-task Stability
        lines.append(f"### Per-task Stability")
        lines.append(f"")
        lines.append(f"| 任务ID | 类别 | Intent | Pass Count | Repeat | Pass Rate | Status |")
        lines.append(f"|--------|------|--------|------------|--------|-----------|--------|")
        for pt in sorted(per_task, key=lambda x: x["task_id"]):
            status = pt.get("status", "stable_pass")
            lines.append(
                f"| {pt['task_id']} | {pt.get('category', '?')} | {pt.get('intent_level', 'execute')} | "
                f"{pt['pass_count']} | {pt['repeat']} | {_fmt_pct(pt['pass_rate'])} | {status} |"
            )
        lines.append(f"")

        # Flaky Tasks Detail
        flaky_tasks = [pt for pt in per_task if pt.get("status") == "flaky"]
        if flaky_tasks:
            lines.append(f"### Flaky Tasks Detail")
            lines.append(f"")
            lines.append(f"| 任务ID | 类别 | Intent | Pass Count | Repeat | Pass Rate | Failure Reasons |")
            lines.append(f"|--------|------|--------|------------|--------|-----------|-----------------|")
            for pt in sorted(flaky_tasks, key=lambda x: x["task_id"]):
                reasons = pt.get("failure_reasons", [])
                reason_str = "; ".join(reasons[:3]) if reasons else "N/A"
                lines.append(
                    f"| {pt['task_id']} | {pt.get('category', '?')} | {pt.get('intent_level', 'execute')} | "
                    f"{pt['pass_count']} | {pt['repeat']} | {_fmt_pct(pt['pass_rate'])} | {reason_str} |"
                )
            lines.append(f"")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
