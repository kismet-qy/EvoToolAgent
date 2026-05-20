"""SOP Candidate 生成脚本 — 从 eval JSON 报告中沉淀成功轨迹为 SOP candidates。"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.eval.task_loader import load_tasks
from app.sop.generator import generate_sop_candidates


def _ensure_dir(path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)


def save_json(sop_list: list, output_path: str):
    _ensure_dir(output_path)
    data = []
    for sop in sop_list:
        data.append({
            "sop_id": sop.sop_id,
            "domain": sop.domain,
            "task_type": sop.task_type,
            "intent_level": sop.intent_level,
            "category": sop.category,
            "tool_sequence": sop.tool_sequence,
            "required_tools": sop.required_tools,
            "forbidden_tools": sop.forbidden_tools,
            "response_obligations": sop.response_obligations,
            "preconditions": sop.preconditions,
            "postconditions": sop.postconditions,
            "source_task_ids": sop.source_task_ids,
            "source_trace_ids": sop.source_trace_ids,
            "success_count": sop.success_count,
            "avg_llm_calls": sop.avg_llm_calls,
            "avg_total_tokens": sop.avg_total_tokens,
            "avg_latency_ms": sop.avg_latency_ms,
            "status": sop.status,
        })
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def save_markdown(sop_list: list, output_path: str, dataset_name: str):
    _ensure_dir(output_path)
    lines = []
    lines.append(f"# SOP Candidates — {dataset_name}")
    lines.append(f"")
    lines.append(f"**总计**: {len(sop_list)} SOP candidates")
    lines.append(f"")
    lines.append(f"| SOP ID | Task Type | Intent | Category | Tool Sequence | Success | Avg LLM Calls | Avg Tokens | Avg Latency (ms) | Response Obligations |")
    lines.append(f"|--------|-----------|--------|----------|---------------|---------|---------------|------------|------------------|----------------------|")
    for sop in sop_list:
        seq_str = " -> ".join(sop.tool_sequence) if sop.tool_sequence else "N/A"
        obligations = ", ".join(sop.response_obligations) if sop.response_obligations else "N/A"
        llm_calls = f"{sop.avg_llm_calls:.1f}" if sop.avg_llm_calls is not None else "N/A"
        tokens = f"{sop.avg_total_tokens:.0f}" if sop.avg_total_tokens is not None else "N/A"
        latency = f"{sop.avg_latency_ms:.0f}" if sop.avg_latency_ms is not None else "N/A"
        lines.append(
            f"| {sop.sop_id} | {sop.task_type} | {sop.intent_level} | {sop.category} | "
            f"{seq_str} | {sop.success_count} | {llm_calls} | {tokens} | {latency} | {obligations} |"
        )
    lines.append(f"")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description="SOP Candidate Generator")
    parser.add_argument("--report", required=True, help="eval JSON 报告路径")
    parser.add_argument("--tasks", default=None, help="原始评测任务 JSON 路径（可选，用于获取 must_call_tools 等）")
    parser.add_argument("--output-dir", default=None, help="输出目录")
    args = parser.parse_args()

    # 读取 eval 报告
    with open(args.report, "r", encoding="utf-8") as f:
        report = json.load(f)

    dataset_name = report.get("dataset", "unknown")
    task_scores = report.get("task_results", [])
    print(f"从 {args.report} 加载 {len(task_scores)} 条任务结果")

    # 读取原始任务文件（可选）
    tasks = None
    if args.tasks:
        tasks = load_tasks(args.tasks)
        print(f"从 {args.tasks} 加载 {len(tasks)} 条原始任务定义")

    # 生成 SOP candidates
    candidates = generate_sop_candidates(task_scores, tasks=tasks)
    print(f"生成 {len(candidates)} 个 SOP candidates")

    # 输出目录
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = args.output_dir or os.path.join(project_root, "data", "sop_candidates")
    os.makedirs(out_dir, exist_ok=True)

    json_path = os.path.join(out_dir, f"{dataset_name}_sop_candidates.json")
    md_path = os.path.join(out_dir, f"{dataset_name}_sop_candidates.md")

    save_json(candidates, json_path)
    save_markdown(candidates, md_path, dataset_name)

    print(f"\nSOP candidates 已生成:")
    print(f"  JSON: {json_path}")
    print(f"  Markdown: {md_path}")

    # 摘要
    task_types = set(sop.task_type for sop in candidates)
    print(f"\n=== 摘要 ===")
    print(f"总计: {len(candidates)} SOP candidates")
    print(f"Task types: {', '.join(sorted(task_types))}")
    for sop in candidates:
        print(f"  {sop.sop_id}: {sop.task_type} [{sop.intent_level}] "
              f"tools={sop.tool_sequence} success={sop.success_count}")


if __name__ == "__main__":
    main()
