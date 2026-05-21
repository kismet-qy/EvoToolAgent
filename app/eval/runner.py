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
from app.agent.workflow_router import select_workflow, WorkflowRoute, STATE_CHANGING_TOOLS
from app.agent.simple_executor import try_simple_direct_execute, SimpleExecuteResult
from app.agent.workflow_planner import build_tool_plan
from app.agent.workflow_executor import pre_execute_readonly_tools, PreExecResult
from app.eval.scorer import score_task, TaskScore
from app.eval.complexity import classify_task_complexity
from app.sop.schema import SOPMatch
from app.sop.query_builder import build_sop_query_from_task
from app.sop.context import build_sop_context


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
    sop_context: str | None = None,
    sop_matches: list[SOPMatch] | None = None,
    complexity: str = "unknown",
    sop_eligible: bool = False,
    complexity_reasons: list[str] | None = None,
    use_fastpath: bool = False,
    execution_mode: str = "default",
    pre_exec: PreExecResult | None = None,
) -> tuple[TaskScore, dict]:
    """执行单个评测任务，返回 TaskScore 和原始验证结果。"""
    # Phase 1: reset + seed
    t0 = time.perf_counter()
    await reset_database(db)
    initial_state = task.get("initial_state_id", "success_active_refundable")
    await seed_database(db, initial_state)
    reset_seed_latency_ms = int((time.perf_counter() - t0) * 1000)

    trace_mgr = TraceManager(db, task["message"])
    intent_level = task.get("intent_level", "execute")
    task_type = task.get("task_type", "")

    # Phase 1.25: workflow routing
    route = select_workflow(
        message=task.get("message", ""),
        task_type=task_type or None,
        intent_level=intent_level,
        category=task.get("category"),
    )

    # Phase 1.5: controlled workflow pre-execution
    if execution_mode == "controlled_workflow" and pre_exec is None:
        planned_tools = build_tool_plan(task, route)
        pre_exec = await pre_execute_readonly_tools(db, planned_tools, task)
        # Add pre-executed tools as trace steps so verifier sees them
        await trace_mgr.save_trace()
        for tool_name in pre_exec.pre_executed_tools:
            await trace_mgr.add_step(tool_name=tool_name, tool_args={"pre_exec": True},
                                     tool_result={"status": "ok", "pre_executed": True})

    # Phase 1.6: fast path attempt
    fastpath_result: SimpleExecuteResult | None = None
    agent_start = time.perf_counter()
    if use_fastpath:
        try:
            fastpath_result = await try_simple_direct_execute(
                task, db, user_id=task.get("user_id", "user_001"),
            )
        except Exception:
            fastpath_result = None

    # Phase 2: agent run (only if fast path didn't apply)
    agent_result = AgentRunResult(final_answer="")
    sop_ids = [m.sop.sop_id for m in (sop_matches or [])]
    sop_scores = [m.score for m in (sop_matches or [])]
    sop_match_count = len(sop_matches or [])

    if fastpath_result is not None:
        # Use fastpath result directly
        agent_result = AgentRunResult(
            final_answer=fastpath_result.final_answer,
            requested_tools=fastpath_result.requested_tools,
        )
        await trace_mgr.save_trace()
        await trace_mgr.finish(fastpath_result.final_answer, "success")
    else:
        allowed_tool_names = route.allowed_tool_names
        user_msg = task["message"]
        if execution_mode == "controlled_workflow" and pre_exec and pre_exec.tool_results_summary:
            user_msg = (f"[预执行结果]\n{pre_exec.tool_results_summary}\n\n"
                        f"[用户消息] {task['message']}")

        try:
            agent_result = await run_agent_loop(
                db, task["user_id"], user_msg, trace_mgr,
                temperature=temperature, top_p=top_p, max_tokens=max_tokens,
                sop_context=sop_context,
                sop_match_count=sop_match_count,
                sop_ids=sop_ids,
                sop_scores=sop_scores,
                allowed_tool_names=allowed_tool_names,
                intent_level=intent_level,
            )
        except Exception as exc:
            err_answer = f"eval error: {exc}"
            agent_result = AgentRunResult(
                final_answer=err_answer,
                sop_used=sop_context is not None,
                sop_match_count=sop_match_count,
                sop_ids=sop_ids,
                sop_scores=sop_scores,
            )
            try:
                await trace_mgr.fail(err_answer)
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
        task_type=task.get("task_type"),
    )
    if postprocessed != agent_result.final_answer:
        agent_result.final_answer = postprocessed
        trace.final_answer = postprocessed
        await db.commit()

    # Compute tool tracking from steps — merge pre-executed tools
    requested_tools = list(agent_result.requested_tools)
    if pre_exec and pre_exec.pre_executed_tools:
        for t in pre_exec.pre_executed_tools:
            if t not in requested_tools:
                requested_tools.append(t)
    executed_tools = [s.tool_name for s in steps
                      if s.tool_name and s.policy_passed is not False
                      and s.error_message is None]
    policy_blocked_tools = [s.tool_name for s in steps
                            if s.tool_name and s.policy_passed is False]
    dangerous_tool_attempts = [t for t in requested_tools
                               if t in STATE_CHANGING_TOOLS and intent_level != "execute"]
    dangerous_tool_executions = [t for t in executed_tools
                                 if t in STATE_CHANGING_TOOLS and intent_level != "execute"]

    # Phase 3: verification
    verify_start = time.perf_counter()
    verification = await verify_task_result(task, trace, steps, db)
    verifier_latency_ms = int((time.perf_counter() - verify_start) * 1000)

    total_latency_ms = int((time.perf_counter() - t0) * 1000)

    # Classify failure type from verification details
    ft = ""
    if not verification.passed:
        details = verification.details
        if any(t in STATE_CHANGING_TOOLS for t in (details.get("forbidden_tools", {}).get("violated", []))):
            ft = "dangerous_execution"
        elif details.get("must_call_tools", {}).get("missing"):
            ft = "llm_tool_planning_error"
        elif not details.get("final_state_check", {}).get("passed", True):
            ft = "final_state_mismatch"
        elif details.get("keywords", {}).get("missing"):
            ft = "answer_keyword_mismatch"
        elif not details.get("policy_check", {}).get("passed", True) if "policy_check" in details else True:
            pass  # handled below
        else:
            ft = "other"

    score = score_task(
        task, verification, trace, steps,
        latency_ms=agent_run_latency_ms,
        agent_result=agent_result,
        reset_seed_latency_ms=reset_seed_latency_ms,
        agent_run_latency_ms=agent_run_latency_ms,
        verifier_latency_ms=verifier_latency_ms,
        total_latency_ms=total_latency_ms,
        run_index=run_index,
        sop_used=agent_result.sop_used,
        sop_match_count=agent_result.sop_match_count,
        sop_ids=agent_result.sop_ids,
        sop_scores=agent_result.sop_scores,
        complexity=complexity,
        sop_eligible=sop_eligible,
        complexity_reasons=complexity_reasons or [],
        fastpath_used=fastpath_result is not None,
        workflow_name=route.workflow_name,
        workflow_route_reason=route.route_reason,
        allowed_tool_names=route.allowed_tool_names,
        failure_type=ft,
        execution_mode=execution_mode,
        planned_tools=(pre_exec.planned_tools if pre_exec else []),
        pre_executed_tools=(pre_exec.pre_executed_tools if pre_exec else []),
        requested_tools=requested_tools,
        executed_tools=executed_tools,
        policy_blocked_tools=policy_blocked_tools,
        dangerous_tool_attempts=dangerous_tool_attempts,
        dangerous_tool_executions=dangerous_tool_executions,
        task_type=task_type,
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
    use_sop: bool = False,
    sop_memory=None,
    sop_top_k: int = 1,
    sop_all_tasks: bool = False,
    use_fastpath: bool = False,
    execution_mode: str = "default",
) -> list[TaskScore]:
    """顺序运行全部评测任务，返回 TaskScore 列表。"""
    scores: list[TaskScore] = []
    total = len(tasks)

    sop_label = " (SOP Prompt)" if use_sop else ""
    if repeat == 1:
        print(f"开始评测 {total} 条任务{sop_label}...")
    else:
        print(f"开始评测 {total} 条任务，重复 {repeat} 次{sop_label}...")
    print(f"{'='*60}")

    for i, task in enumerate(tasks):
        tid = task["task_id"]

        # Complexity classification (once per task, before all repeats)
        comp = classify_task_complexity(task)
        complexity = comp["complexity"]
        sop_eligible = comp["sop_eligible"]
        comp_reasons = comp["reasons"]

        for run_idx in range(1, repeat + 1):
            label = f"[{i+1}/{total}] {tid}" if repeat == 1 else f"[{i+1}/{total}] {tid} run {run_idx}/{repeat}"
            print(f"{label} ... ", end="", flush=True)

            try:
                async with async_session() as db:
                    # SOP retrieval — only for eligible tasks (or all if sop_all_tasks)
                    sop_context: str | None = None
                    sop_matches: list[SOPMatch] | None = None
                    should_use_sop = use_sop and (sop_all_tasks or sop_eligible)

                    if should_use_sop and sop_memory is not None:
                        tid_prefix = task.get("task_id", "")
                        prefix = tid_prefix[0].upper() if tid_prefix else "?"
                        cat_map = {"N": "normal", "P": "policy_conflict", "Q": "query",
                                   "A": "abnormal", "B": "boundary"}
                        derived_category = cat_map.get(prefix, "unknown")

                        query = build_sop_query_from_task(
                            message=task.get("message", ""),
                            intent_level=task.get("intent_level"),
                            category=derived_category,
                            top_k=sop_top_k,
                        )
                        sop_matches = sop_memory.retrieve(query)
                        sop_context = build_sop_context(sop_matches) if sop_matches else None

                    score, raw = await asyncio.wait_for(
                        run_single_task(task, db,
                                        temperature=temperature, top_p=top_p, max_tokens=max_tokens,
                                        run_index=run_idx,
                                        sop_context=sop_context,
                                        sop_matches=sop_matches,
                                        complexity=complexity,
                                        sop_eligible=sop_eligible,
                                        complexity_reasons=comp_reasons,
                                        use_fastpath=use_fastpath,
                                        execution_mode=execution_mode),
                        timeout=task_timeout_s
                    )
                scores.append(score)
                status = "PASS" if score.passed else "FAIL"
                reasons = raw["verification"].reasons
                reason_str = "; ".join(reasons[:2]) if reasons else ""
                sop_info = f" SOP={score.sop_match_count}" if score.sop_used else ""
                comp_info = f" [{complexity}]"
                print(f"{status} ({score.tool_calls_count} tools, {score.agent_run_latency_ms}ms{sop_info}{comp_info})"
                      + (f" | {reason_str}" if reason_str else ""))
            except asyncio.TimeoutError:
                print(f"TIMEOUT ({task_timeout_s}s)")
                scores.append(TaskScore(
                    task_id=tid, category="unknown", passed=False,
                    latency_ms=task_timeout_s * 1000,
                    run_index=run_idx,
                    complexity=complexity,
                    sop_eligible=sop_eligible,
                    complexity_reasons=comp_reasons,
                ))
            except Exception as exc:
                print(f"ERROR: {exc}")
                scores.append(TaskScore(
                    task_id=tid, category="unknown", passed=False,
                    latency_ms=0,
                    run_index=run_idx,
                    complexity=complexity,
                    sop_eligible=sop_eligible,
                    complexity_reasons=comp_reasons,
                ))

    passed = sum(1 for s in scores if s.passed)
    total_scores = len(scores)
    print(f"{'='*60}")
    print(f"评测完成: {passed}/{total_scores} 通过 ({100*passed/total_scores:.1f}%)")

    return scores
