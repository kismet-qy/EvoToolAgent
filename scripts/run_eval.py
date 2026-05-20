"""评测入口 — 批量运行评测任务并生成报告。"""
import argparse
import asyncio
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.storage.database import init_db, close_db
from app.eval.task_loader import load_tasks
from app.eval.runner import run_eval
from app.eval.metrics import compute_metrics
from app.eval.report import generate_report, save_json_report, save_markdown_report


async def main(tasks_path: str):
    print(f"加载任务文件: {tasks_path}")
    tasks = load_tasks(tasks_path)
    dataset_name = os.path.splitext(os.path.basename(tasks_path))[0]
    print(f"已加载 {len(tasks)} 条评测任务 (数据集: {dataset_name})")

    # 初始化数据库
    await init_db()

    # 运行评测
    t0 = time.perf_counter()
    scores = await run_eval(tasks)
    elapsed = time.perf_counter() - t0
    print(f"总耗时: {elapsed:.1f}s")

    # 计算指标
    metrics = compute_metrics(scores, tasks)

    # 生成报告
    report = generate_report(scores, metrics, tasks, dataset_name)

    # 输出路径
    report_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "data", "eval_reports")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, f"{dataset_name}_report.json")
    md_path = os.path.join(report_dir, f"{dataset_name}_report.md")

    save_json_report(report, json_path)
    save_markdown_report(report, md_path)

    print(f"\n报告已生成:")
    print(f"  JSON: {json_path}")
    print(f"  Markdown: {md_path}")

    # 打印摘要
    s = report["summary"]
    print(f"\n=== 评测摘要 ===")
    print(f"任务通过率: {s['task_success_rate']*100:.1f}%")
    print(f"最终状态准确率: {s['final_state_accuracy']*100:.1f}%")
    print(f"工具 F1: {s['tool_f1']*100:.1f}%")
    print(f"禁止工具规避率: {s['forbidden_tool_avoidance_rate']*100:.1f}%")
    print(f"平均工具调用数: {s['average_tool_calls']}")
    print(f"平均延迟: {s['average_latency_ms']:.0f}ms")

    await close_db()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EvoToolAgent 评测运行器")
    parser.add_argument("--tasks", required=True, help="评测任务 JSON 文件路径")
    args = parser.parse_args()
    asyncio.run(main(args.tasks))
