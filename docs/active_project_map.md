# Active Project Map

> 生成时间: 2026-05-21 | V1.7.3 slimming 后

## Active Source (unchanged)

```
app/
├── main.py
├── agent/
│   ├── loop.py              # Agent main loop
│   ├── executor.py          # Tool executor + policy + hard gate
│   ├── policy_checker.py    # cancel_order + change_seat policies
│   ├── verifier.py          # Action verifier
│   ├── trace.py             # Trace manager
│   ├── workflow_router.py   # Task → workflow routing
│   ├── response_postprocessor.py
│   ├── simple_executor.py   # Fastpath (experimental)
│   └── tool_router.py       # Legacy tool router (deprecated)
├── tools/
│   ├── base.py, order_tool.py, flight_tool.py,
│   ├── refund_tool.py, seat_tool.py, user_tool.py
├── storage/
│   ├── models.py, seed.py, database.py
├── eval/
│   ├── runner.py, scorer.py, metrics.py, report.py
│   ├── task_loader.py, answer_check.py, complexity.py
├── api/
│   ├── chat.py, tools.py, traces.py
├── sop/                     # SOP code retained (paused)
│   ├── schema.py, generator.py, memory.py
│   ├── context.py, query_builder.py
└── core/
    ├── config.py, llm.py
```

## Active Scripts

```
scripts/
├── run_eval.py              # Main eval entry
├── run_demo.py              # HTTP demo
├── init_db.py               # DB setup
├── validate_eval_tasks.py   # Task validator
├── generate_airline_baseline_tasks.py
├── generate_airline_seat_tasks.py
├── generate_airline_complex_tasks.py
├── build_sop_memory.py      # SOP (paused)
├── generate_sop_candidates.py # SOP (paused)
└── retrieve_sop.py          # SOP (paused)
```

## Active Task Sets

```
data/eval_tasks/
├── airline_small.json       # 58 tasks (dev regression)
├── airline_baseline.json    # 140 tasks (primary benchmark)
└── airline_seat.json        # 32 tasks (seat workflow)
```

## Active Reports (latest runs only)

```
data/eval_reports/
├── airline_small_report.*       # Latest small
├── airline_baseline_report.*    # Latest baseline
├── airline_baseline_repeat3_report.* # Latest repeat=3
├── airline_seat_report.*        # Latest seat
```

## Archived Categories

| Archive | Contents |
|---------|----------|
| `archive/sop_experiments/` | SOP candidates + memory data (V1.3-V1.4) |
| `archive/fastpath_experiments/` | Fastpath smoke test reports (V1.6) |
| `archive/old_reports/` | 10 historical eval/experiment reports |
| `archive/old_task_sets/` | airline_complex.json (deprecated) |

## Files Not Moved (uncertain)

| File | Reason |
|------|--------|
| `app/sop/*` | Source code, may be reused for V1.6+ SOP Executor |
| `app/agent/tool_router.py` | Could be removed but kept as reference |
| `app/agent/simple_executor.py` | Experimental but kept in source tree |
| `scripts/generate_airline_complex_tasks.py` | Generator kept, data moved to archive |
| `scripts/build_sop_memory.py` | SOP tooling kept (paused) |
| `scripts/generate_sop_candidates.py` | SOP tooling kept (paused) |
| `scripts/retrieve_sop.py` | SOP tooling kept (paused) |
| `data/eval_reports/airline_complex_report.*` | Moved to archive |
