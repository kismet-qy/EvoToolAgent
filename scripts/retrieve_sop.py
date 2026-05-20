"""SOP 检索脚本 — 手动检索 SOP memory。"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.sop.memory import SOPMemory
from app.sop.schema import SOPSearchQuery


def main():
    parser = argparse.ArgumentParser(description="SOP Memory Retriever")
    parser.add_argument("--memory", required=True, help="SOP memory JSON 文件路径")
    parser.add_argument("--domain", default="airline", help="domain 过滤")
    parser.add_argument("--task-type", default=None, help="task_type 过滤")
    parser.add_argument("--intent-level", default=None, help="intent_level 过滤")
    parser.add_argument("--category", default=None, help="category 过滤")
    parser.add_argument("--tool-sequence", default=None, help="tool_sequence，逗号分隔，如 get_order_info,calculate_refund,cancel_order")
    parser.add_argument("--top-k", type=int, default=5, help="返回数量")
    args = parser.parse_args()

    # Load memory
    memory = SOPMemory.load_from_json(args.memory)
    print(f"从 {args.memory} 加载 {len(memory.candidates)} SOPs")

    # Build query
    tool_seq = None
    if args.tool_sequence:
        tool_seq = [t.strip() for t in args.tool_sequence.split(",") if t.strip()]

    query = SOPSearchQuery(
        domain=args.domain,
        task_type=args.task_type or None,
        intent_level=args.intent_level or None,
        category=args.category or None,
        tool_sequence=tool_seq,
        top_k=args.top_k,
    )

    print(f"\n查询: domain={query.domain}, task_type={query.task_type}, "
          f"intent_level={query.intent_level}, category={query.category}, "
          f"tool_sequence={query.tool_sequence}, top_k={query.top_k}")
    print(f"")

    # Retrieve
    results = memory.retrieve(query)

    if not results:
        print("无匹配结果。")
        return

    print(f"匹配 {len(results)} 条结果:")
    print(f"{'='*80}")
    for i, m in enumerate(results, 1):
        s = m.sop
        seq_str = " -> ".join(s.tool_sequence) if s.tool_sequence else "N/A"
        print(f"[{i}] score={m.score} | {s.sop_id}")
        print(f"    task_type: {s.task_type}")
        print(f"    intent_level: {s.intent_level}")
        print(f"    category: {s.category}")
        print(f"    tool_sequence: {seq_str}")
        print(f"    success_count: {s.success_count}")
        print(f"    match_reasons: {', '.join(m.match_reasons)}")
        print()


if __name__ == "__main__":
    main()
