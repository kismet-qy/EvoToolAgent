# EvoToolAgent-Airline 项目文件清点

> 生成时间: 2026-05-21 | 仅清点，不删除

## 1. Active Core Source Files

### Agent Loop & Execution
| File | Purpose |
|------|---------|
| app/agent/loop.py | Agent 主循环 (LLM 多轮工具调用) |
| app/agent/executor.py | 工具执行器 + Policy 集成 + 硬 gate |
| app/agent/policy_checker.py | 退票 5 规则 + 换座 8 规则 |
| app/agent/trace.py | Trace 管理器 |
| app/agent/verifier.py | Action Verifier (7 类检查) |
| app/agent/response_postprocessor.py | 通用确认提示追加 |
| app/agent/workflow_router.py | 任务→业务流路由 |
| app/agent/simple_executor.py | 简单任务 fast path |
| app/agent/tool_router.py | (V1.6 旧版，保留作参考) |

### Tools
| File | Purpose |
|------|---------|
| app/tools/base.py | 工具基类 + 注册表 |
| app/tools/order_tool.py | get_order_info |
| app/tools/flight_tool.py | get_flight_info |
| app/tools/refund_tool.py | calculate_refund, cancel_order |
| app/tools/seat_tool.py | get_seat_map, change_seat |
| app/tools/user_tool.py | get_user_info |

### Storage
| File | Purpose |
|------|---------|
| app/storage/models.py | ORM: User, Passenger, Aircraft, Seat, FlightSeat, Flight, Order, Refund, Trace, TraceStep |
| app/storage/seed.py | 12 个 seed states + 基础 aircraft/seat 数据 |
| app/storage/database.py | SQLite + aiosqlite 连接 |

### Eval
| File | Purpose |
|------|---------|
| app/eval/runner.py | 评测执行器 (single+repeat+SOP+fastpath) |
| app/eval/scorer.py | TaskScore + score_task |
| app/eval/metrics.py | EvalMetrics + compute_metrics |
| app/eval/report.py | JSON/MD 报告生成 |
| app/eval/task_loader.py | 任务 JSON 加载 |
| app/eval/answer_check.py | 答案语义检查 (同义词组) |
| app/eval/complexity.py | 复杂度路由器 |

### Core
| File | Purpose |
|------|---------|
| app/core/config.py | Settings (.env) |
| app/core/llm.py | LLM 客户端 + LLMResponse |

### API
| File | Purpose |
|------|---------|
| app/main.py | FastAPI 入口 |
| app/api/chat.py | POST /chat |
| app/api/tools.py | POST /tools/call |
| app/api/traces.py | GET /traces/{id} |

## 2. Active Scripts

| File | Purpose |
|------|---------|
| scripts/run_eval.py | 评测入口 |
| scripts/run_demo.py | Demo 脚本 (HTTP) |
| scripts/init_db.py | 数据库初始化 |
| scripts/validate_eval_tasks.py | 任务 JSON 静态校验 |
| scripts/generate_airline_baseline_tasks.py | 140-task baseline 生成器 |
| scripts/generate_airline_complex_tasks.py | 32-task complex 生成器 |
| scripts/generate_airline_seat_tasks.py | 32-task seat 生成器 |

## 3. Active Eval Task Files

| File | Tasks | Status |
|------|-------|--------|
| data/eval_tasks/airline_small.json | 58 | dev regression set |
| data/eval_tasks/airline_baseline.json | 140 | primary benchmark |
| data/eval_tasks/airline_seat.json | 32 | seat workflow |
| data/eval_tasks/airline_complex.json | 32 | deprecated-for-SOP |

## 4. Generated Reports (latest runs)

| File | Type | Status |
|------|------|--------|
| airline_small_report.* | Latest small no-SOP | active |
| airline_baseline_report.* | Latest baseline no-SOP | active |
| airline_baseline_repeat3_report.* | Latest repeat=3 | active |
| airline_seat_report.* | Latest seat no-SOP | active |
| airline_small_subset_report.* | Debug subset | active |
| airline_baseline_subset_report.* | Debug subset | active |

## 5. Historical / Experimental Reports

| File | Purpose |
|------|---------|
| airline_small_fastpath_report.* | V1.6 fastpath smoke test |
| airline_complex_report.* | V1.6 complex baseline |
| airline_complex_fastpath_report.* | V1.6 complex fastpath |
| airline_complex_sop_prompt_report.* | V1.5 SOP prompt experiment |
| airline_small_sop_prompt_report.* | V1.5 SOP prompt experiment |
| airline_small_repeat3_report.* | V1.2.2-C repeat eval |

## 6. SOP Artifacts (paused)

| File/Dir | Purpose |
|----------|---------|
| app/sop/schema.py | SOPCandidate, SOPSearchQuery, SOPMatch |
| app/sop/generator.py | SOP candidate 生成器 |
| app/sop/memory.py | SOPMemory (load/save/retrieve) |
| app/sop/context.py | SOP context builder |
| app/sop/query_builder.py | SOP query builder |
| data/sop_candidates/* | V1.3 生成的 candidates |
| data/sop_memory/* | V1.4 构建的 memory |
| scripts/build_sop_memory.py | Memory 构建脚本 |
| scripts/generate_sop_candidates.py | Candidates 生成脚本 |
| scripts/retrieve_sop.py | SOP 检索脚本 |

## 7. Documentation

| File | Status |
|------|--------|
| docs/airline_project_blueprint.md | active — 总设计文档 |
| docs/airline_baseline_plan.md | active — baseline 计划 |
| docs/airline_domain_foundation.md | active — 座位 domain 设计 |
| docs/airline_complexity_and_sop_strategy.md | active — complexity 策略 |
| docs/v1_6_baseline_review_packet.md | active — 最新审查包 |
| docs/project_file_inventory.md | active — 本文件 |
| docs/answer_semantic_check.md | reference |
| docs/confirmation_response_obligation.md | reference |
| docs/performance_instrumentation.md | reference |
| docs/repeat_evaluation.md | reference |
| docs/sop_candidate_generation.md | historical (SOP paused) |
| docs/sop_memory_retrieval.md | historical (SOP paused) |
| docs/sop_prompt_injection.md | historical (SOP paused) |
| docs/boundary_intent_eval.md | historical |
| docs/code_walkthrough.md | historical |
| docs/eval_design.md | historical |
| docs/v1_2_code_walkthrough.md | historical |

## 8. Cleanup Candidates (仅建议，不删除)

- `data/eval_reports/airline_small_sop_prompt_report.*` — V1.5 旧实验
- `data/eval_reports/airline_complex_sop_prompt_report.*` — V1.5 旧实验
- `data/eval_reports/airline_complex_fastpath_report.*` — V1.6 fastpath smoke
- `data/eval_tasks/airline_complex.json` — 不再作为 SOP 验证集
- `app/agent/tool_router.py` — 已被 workflow_router.py 取代
