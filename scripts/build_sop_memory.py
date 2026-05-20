"""SOP Memory 构建脚本 — 从 candidates JSON 构建 SOP memory JSON/MD。"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.sop.memory import SOPMemory


def save_markdown(memory: SOPMemory, output_path: str, name: str):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    sops = sorted(memory.list_all(), key=lambda s: s.success_count, reverse=True)
    lines = []
    lines.append(f"# SOP Memory — {name}")
    lines.append(f"")
    lines.append(f"**Total SOPs**: {len(sops)}")
    lines.append(f"")

    # by_task_type
    by_tt: dict[str, int] = {}
    for s in sops:
        by_tt[s.task_type] = by_tt.get(s.task_type, 0) + 1
    lines.append(f"## By Task Type")
    lines.append(f"")
    lines.append(f"| Task Type | Count |")
    lines.append(f"|-----------|-------|")
    for tt, cnt in sorted(by_tt.items()):
        lines.append(f"| {tt} | {cnt} |")
    lines.append(f"")

    # by_intent_level
    by_il: dict[str, int] = {}
    for s in sops:
        by_il[s.intent_level] = by_il.get(s.intent_level, 0) + 1
    lines.append(f"## By Intent Level")
    lines.append(f"")
    lines.append(f"| Intent Level | Count |")
    lines.append(f"|-------------|-------|")
    for il, cnt in sorted(by_il.items()):
        lines.append(f"| {il} | {cnt} |")
    lines.append(f"")

    # by_category
    by_cat: dict[str, int] = {}
    for s in sops:
        by_cat[s.category] = by_cat.get(s.category, 0) + 1
    lines.append(f"## By Category")
    lines.append(f"")
    lines.append(f"| Category | Count |")
    lines.append(f"|----------|-------|")
    for cat, cnt in sorted(by_cat.items()):
        lines.append(f"| {cat} | {cnt} |")
    lines.append(f"")

    # All SOPs
    lines.append(f"## All SOPs")
    lines.append(f"")
    lines.append(f"| SOP ID | Task Type | Intent | Category | Tool Sequence | Success | Avg LLM Calls | Avg Tokens | Avg Latency (ms) | Status |")
    lines.append(f"|--------|-----------|--------|----------|---------------|---------|---------------|------------|------------------|--------|")
    for s in sops:
        seq = " -> ".join(s.tool_sequence) if s.tool_sequence else "N/A"
        llm = f"{s.avg_llm_calls:.1f}" if s.avg_llm_calls is not None else "N/A"
        tok = f"{s.avg_total_tokens:.0f}" if s.avg_total_tokens is not None else "N/A"
        lat = f"{s.avg_latency_ms:.0f}" if s.avg_latency_ms is not None else "N/A"
        lines.append(
            f"| {s.sop_id} | {s.task_type} | {s.intent_level} | {s.category} | "
            f"{seq} | {s.success_count} | {llm} | {tok} | {lat} | {s.status} |"
        )
    lines.append(f"")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description="SOP Memory Builder")
    parser.add_argument("--candidates", required=True, help="SOP candidates JSON 文件路径")
    parser.add_argument("--output-dir", default=None, help="输出目录")
    args = parser.parse_args()

    # Load candidates
    memory = SOPMemory.load_from_json(args.candidates)
    name = os.path.splitext(os.path.basename(args.candidates))[0].replace("_sop_candidates", "")
    print(f"从 {args.candidates} 加载 {len(memory.candidates)} SOP candidates")

    # Output directory
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = args.output_dir or os.path.join(project_root, "data", "sop_memory")
    os.makedirs(out_dir, exist_ok=True)

    json_path = os.path.join(out_dir, f"{name}_sop_memory.json")
    md_path = os.path.join(out_dir, f"{name}_sop_memory.md")

    memory.save_to_json(json_path)
    save_markdown(memory, md_path, name)

    print(f"\nSOP Memory 已构建:")
    print(f"  JSON: {json_path}")
    print(f"  Markdown: {md_path}")
    print(f"  Total SOPs: {len(memory.candidates)}")


if __name__ == "__main__":
    main()
