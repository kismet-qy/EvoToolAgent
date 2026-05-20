"""评测执行器 — 批量运行评测任务并收集结果。"""
import time
import asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.storage.database import async_session
from app.storage.models import TraceStep
from app.storage.seed import reset_database, seed_database
from app.agent.loop import run_agent_loop, AgentRunResult
from app.agent.trace import TraceManager
from app.agent.verifier import verify_task_result
from app.agent.response_postprocessor import ensure_confirmation_prompt
from app.eval.scorer import score_task, TaskScore


async def _get_steps(db: AsyncSession, trace_id: str) -> list[TraceStep]:
    """从数据库查询 trace 的所有步骤（避免 lazy load 问题）。"""
    result = await db.execute(
        select(TraceStep).where(TraceStep.trace_id == trace_id).order_by(TraceStep.step_index)
    )
    return list(result.scalars().all())


async def run_single_task(
    task: dict, db: AsyncSession,
    temperature: float | None = None,
    top_p: float | None = None,
    max_tokens: int | None = None,
    run_index: int = 1,
) -> tuple[TaskScore, dict]:
    """执行单个评测任务，返回 TaskScore 和原始验证结果。"""
    # Phase 1: reset + seed
    t0 = time.perf_counter()
    await reset_database(db)
    initial_state = task.get("initial_state_id", "success_active_refundable")
    await seed_database(db, initial_state)
    reset_seed_latency_ms = int((time.perf_counter() - t0) * 1000)

    trace_mgr = TraceManager(db, task["message"])

    # Phase 2: agent run
    agent_start = time.perf_counter()
    agent_result = AgentRunResult(final_answer="")
    try:
        agent_result = await run_agent_loop(
            db, task["user_id"], task["message"], trace_mgr,
            temperature=temperature, top_p=top_p, max_tokens=max_tokens,
        )
    except Exception as exc:
        final_answer = f"eval error: {exc}"
        agent_result = AgentRunResult(final_answer=final_answer)
        try:
            await trace_mgr.fail(final_answer)
        except Exception:
            pass
    agent_run_latency_ms = int((time.perf_counter() - agent_start) * 1000)

    trace = trace_mgr.trace
    steps = await _get_steps(db, trace.id)

    # Phase 2.5: response postprocessing (V1.2.2-B)
    tool_sequence = [s.tool_name for s in steps if s.tool_name]
    postprocessed = ensure_confirmation_prompt(
        final_answer=agent_result.final_answer,
        intent_level=task.get("intent_level"),
        tool_sequence=tool_sequence,
    )
    if postprocessed != agent_result.final_answer:
        agent_result.final_answer = postprocessed
        trace.final_answer = postprocessed
        await db.commit()

    # Phase 3: verification
    verify_start = time.perf_counter()
    verification = await verify_task_result(task, trace, steps, db)
    verifier_latency_ms = int((time.perf_counter() - verify_start) * 1000)

    total_latency_ms = int((time.perf_counter() - t0) * 1000)

    score = score_task(
        task, verification, trace, steps,
        latency_ms=agent_run_latency_ms,
        agent_result=agent_result,
        reset_seed_latency_ms=reset_seed_latency_ms,
        agent_run_latency_ms=agent_run_latency_ms,
        verifier_latency_ms=verifier_latency_ms,
        total_latency_ms=total_latency_ms,
        run_index=run_index,
    )

    return score, {"verification": verification, "final_answer": agent_result.final_answer,
                   "trace_status": trace.status}


async def run_eval(
    tasks: list[dict],
    task_timeout_s: float = 120.0,
    temperature: float | None = None,
    top_p: float | None = None,
    max_tokens: int | None = None,
    repeat: int = 1,
) -> list[TaskScore]:
    """顺序运行全部评测任务，返回 TaskScore 列表。"""
    scores: list[TaskScore] = []
    total = len(tasks)

    if repeat == 1:
        print(f"开始评测 {total} 条任务...")
    else:
        print(f"开始评测 {total} 条任务，重复 {repeat} 次...")
    print(f"{'='*60}")

    for i, task in enumerate(tasks):
        tid = task["task_id"]

        for run_idx in range(1, repeat + 1):
            label = f"[{i+1}/{total}] {tid}" if repeat == 1 else f"[{i+1}/{total}] {tid} run {run_idx}/{repeat}"
            print(f"{label} ... ", end="", flush=True)

            try:
                async with async_session() as db:
                    score, raw = await asyncio.wait_for(
                        run_single_task(task, db,
                                        temperature=temperature, top_p=top_p, max_tokens=max_tokens,
                                        run_index=run_idx),
                        timeout=task_timeout_s
                    )
                scores.append(score)
                status = "PASS" if score.passed else "FAIL"
                reasons = raw["verification"].reasons
                reason_str = "; ".join(reasons[:2]) if reasons else ""
                print(f"{status} ({score.tool_calls_count} tools, {score.agent_run_latency_ms}ms)"
                      + (f" | {reason_str}" if reason_str else ""))
            except asyncio.TimeoutError:
                print(f"TIMEOUT ({task_timeout_s}s)")
                scores.append(TaskScore(
                    task_id=tid, category="unknown", passed=False,
                    latency_ms=task_timeout_s * 1000,
                    run_index=run_idx,
                ))
            except Exception as exc:
                print(f"ERROR: {exc}")
                scores.append(TaskScore(
                    task_id=tid, category="unknown", passed=False,
                    latency_ms=0,
                    run_index=run_idx,
                ))

    passed = sum(1 for s in scores if s.passed)
    total_scores = len(scores)
    print(f"{'='*60}")
    print(f"评测完成: {passed}/{total_scores} 通过 ({100*passed/total_scores:.1f}%)")

    return scores
