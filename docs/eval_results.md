# Evaluation Results

All results reproduced on commit `[HEAD]`.

| Eval Suite | Result |
|---|---|
| Smoke Eval | 17/17 |
| Dialogue State Eval | 10/10 |
| Session Context Eval | 12/12 |
| Gated RAG Eval | 12/12 |
| Order-aware RAG Eval | 10/10 |
| RAG Scale Eval | metadata_keyword 29/30; bm25 29/30 |
| Redis Session Eval | 5/5 |
| MCP Tools Eval | 15/15 |
| Multi-user Eval | 8/8 |
| Formal Eval | 87/87 |
| Tau-style Eval | 20/20 pass^3; 60/60 trials |

## Reproducing

```bash
# Seed database
python scripts/seed_db.py --reset

# Core regression
python scripts/run_smoke_eval.py
python scripts/run_dialogue_state_eval.py
python scripts/run_session_context_eval.py

# RAG
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_gated_rag_chat_eval.py
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_order_aware_rag_eval.py
python scripts/run_rag_scale_eval.py

# Extended
python scripts/run_formal_eval.py
python scripts/run_tau_style_eval.py
python scripts/run_multi_user_eval.py

# Infrastructure
python scripts/check_postgres_compat.py
USE_REDIS_SESSION=true python scripts/run_redis_session_eval.py
python scripts/run_mcp_tools_eval.py

# Summary
python scripts/run_eval_suite_summary.py
```

Generated reports are written to `reports/` (not committed). See `reports/README.md`.
