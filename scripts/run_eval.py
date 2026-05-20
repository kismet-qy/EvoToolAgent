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
from app.core.config import settings


async def main(tasks_path: str, strict: bool = False, repeat: int = 1):
    print(f"加载任务文件: {tasks_path}")
    tasks = load_tasks(tasks_path)
    dataset_name = os.path.splitext(os.path.basename(tasks_path))[0]
    print(f"已加载 {len(tasks)} 条评测任务 (数据集: {dataset_name})")
    if repeat > 1:
        print(f"重复次数: {repeat}")

    # 初始化数据库
    await init_db()

    # 确定 LLM 参数
    if strict:
        temperature = settings.STRICT_EVAL_TEMPERATURE
        print(f"评测模式: strict (temperature={temperature})")
    else:
        temperature = settings.EVAL_TEMPERATURE
        print(f"评测模式: eval (temperature={temperature})")

    # 运行评测
    t0 = time.perf_counter()
    scores = await run_eval(
        tasks,
        temperature=temperature,
        top_p=settings.EVAL_TOP_P,
        max_tokens=settings.EVAL_MAX_TOKENS,
        repeat=repeat,
    )
    elapsed = time.perf_counter() - t0
    print(f"总耗时: {elapsed:.1f}s")

    # 计算指标
    metrics = compute_metrics(scores, tasks, repeat=repeat)

    # 生成报告
    report = generate_report(scores, metrics, tasks, dataset_name, repeat=repeat)

    # 输出路径
    report_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "data", "eval_reports")
    os.makedirs(report_dir, exist_ok=True)

    if repeat > 1:
        json_path = os.path.join(report_dir, f"{dataset_name}_repeat{repeat}_report.json")
        md_path = os.path.join(report_dir, f"{dataset_name}_repeat{repeat}_report.md")
    else:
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
    parser.add_argument("--strict", action="store_true", help="启用严格评测模式 (temperature=0.0)")
    parser.add_argument("--repeat", type=int, default=1, help="重复运行次数 (默认 1)")
    args = parser.parse_args()
    asyncio.run(main(args.tasks, strict=args.strict, repeat=args.repeat))
