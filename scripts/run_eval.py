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


async def main(tasks_path: str, strict: bool = False, repeat: int = 1,
               use_sop: bool = False, sop_memory_path: str | None = None,
               sop_top_k: int = 1, sop_all_tasks: bool = False,
               use_fastpath: bool = False, task_ids: list[str] | None = None,
               execution_mode: str = "default"):
    print(f"加载任务文件: {tasks_path}")
    tasks = load_tasks(tasks_path)
    dataset_name = os.path.splitext(os.path.basename(tasks_path))[0]

    # task-ids 过滤
    if task_ids:
        tasks = [t for t in tasks if t["task_id"] in task_ids]
        if not tasks:
            print(f"错误: --task-ids 过滤后无任务")
            await close_db()
            return
        dataset_name = f"{dataset_name}_subset"
        print(f"--task-ids 过滤后: {len(tasks)} 条任务")
    if repeat > 1:
        print(f"重复次数: {repeat}")

    # dry-run-route
    if args.dry_run_route:
        from app.agent.workflow_router import select_workflow
        print(f"\n{'='*90}")
        print(f"Dry-run Route (不调用 LLM)")
        print(f"{'='*90}")
        print(f"{'Task':<8} {'TaskType':<18} {'Intent':<18} {'Category':<16} {'Complexity':<12} {'Workflow':<24} {'AllowedTools'}")
        print(f"{'-'*8} {'-'*18} {'-'*18} {'-'*16} {'-'*12} {'-'*24} {'-'*40}")
        for t in tasks:
            route = select_workflow(
                message=t.get("message", ""),
                task_type=t.get("task_type"),
                intent_level=t.get("intent_level"),
                category=t.get("category"),
            )
            print(f"{t['task_id']:<8} {t.get('task_type','?'):<18} {t.get('intent_level','?'):<18} "
                  f"{t.get('category','?'):<16} {t.get('complexity','?'):<12} "
                  f"{route.workflow_name:<24} {','.join(route.allowed_tool_names)}")
        print(f"{'='*90}")
        await close_db()
        return

    # 初始化数据库
    await init_db()

    # 确定 LLM 参数
    if strict:
        temperature = settings.STRICT_EVAL_TEMPERATURE
        print(f"评测模式: strict (temperature={temperature})")
    else:
        temperature = settings.EVAL_TEMPERATURE
        print(f"评测模式: eval (temperature={temperature})")

    # SOP memory
    sop_memory = None
    if use_sop:
        if not sop_memory_path:
            print("错误: --use-sop 需要 --sop-memory 参数")
            await close_db()
            return
        from app.sop.memory import SOPMemory
        sop_memory = SOPMemory.load_from_json(sop_memory_path)
        scope = "全量任务" if sop_all_tasks else "仅 sop_eligible 任务"
        print(f"SOP Prompt 模式: {sop_memory_path} ({len(sop_memory.candidates)} SOPs, top_k={sop_top_k}, scope={scope})")
    if use_fastpath:
        print(f"Fastpath 模式: 已启用（query_only 简单任务直接执行，跳过 LLM）")

    # 运行评测
    t0 = time.perf_counter()
    scores = await run_eval(
        tasks,
        temperature=temperature,
        top_p=settings.EVAL_TOP_P,
        max_tokens=settings.EVAL_MAX_TOKENS,
        repeat=repeat,
        use_sop=use_sop,
        sop_memory=sop_memory,
        sop_top_k=sop_top_k,
        sop_all_tasks=sop_all_tasks,
        use_fastpath=use_fastpath,
        execution_mode=execution_mode,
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

    suffix = ""
    if use_fastpath:
        suffix += "_fastpath"
    if use_sop:
        suffix += "_sop_prompt"
    if repeat > 1:
        suffix += f"_repeat{repeat}"

    json_path = os.path.join(report_dir, f"{dataset_name}{suffix}_report.json")
    md_path = os.path.join(report_dir, f"{dataset_name}{suffix}_report.md")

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
    if use_sop:
        print(f"平均 SOP 匹配数: {s.get('average_sop_matches', 0)}")

    await close_db()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EvoToolAgent 评测运行器")
    parser.add_argument("--tasks", required=True, help="评测任务 JSON 文件路径")
    parser.add_argument("--strict", action="store_true", help="启用严格评测模式 (temperature=0.0)")
    parser.add_argument("--repeat", type=int, default=1, help="重复运行次数 (默认 1)")
    parser.add_argument("--use-sop", action="store_true", help="启用 SOP Prompt Injection")
    parser.add_argument("--sop-memory", default=None, help="SOP memory JSON 文件路径")
    parser.add_argument("--sop-top-k", type=int, default=1, help="SOP 检索数量 (默认 1，V1.5.1 改为只注入最高分 SOP)")
    parser.add_argument("--sop-all-tasks", action="store_true", help="所有任务都注入 SOP（默认只注入 sop_eligible 任务）")
    parser.add_argument("--use-fastpath", action="store_true", help="启用 simple fast path（query_only 简单任务跳过 LLM）")
    parser.add_argument("--task-ids", default=None, help="只运行指定 task_id，逗号分隔")
    parser.add_argument("--dry-run-route", action="store_true", help="仅输出 workflow 路由结果，不调用 LLM")
    parser.add_argument("--execution-mode", default="default", choices=["default", "controlled_workflow"],
                        help="执行模式：default 或 controlled_workflow")
    args = parser.parse_args()
    task_ids = [t.strip() for t in args.task_ids.split(",")] if args.task_ids else None
    asyncio.run(main(args.tasks, strict=args.strict, repeat=args.repeat,
                     use_sop=args.use_sop, sop_memory_path=args.sop_memory,
                     sop_top_k=args.sop_top_k, sop_all_tasks=args.sop_all_tasks,
                     use_fastpath=args.use_fastpath, task_ids=task_ids,
                     execution_mode=args.execution_mode))
