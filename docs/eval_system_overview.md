# EvoToolAgent — Eval System Overview

## Eval Layers

EvoToolAgent has a layered evaluation system. Each layer tests a different aspect of the system.

### Core Regression (deterministic /chat)

| Eval | Cases | What It Tests |
|---|---|---|
| Smoke Eval | 17 | Core business paths, trace + DB state |
| Session Context Eval | 12 | Multi-turn session consistency, implicit references |
| Dialogue State Eval | 10 | Weak/strong/focus-matched confirmation, RAG interruption safety |

### RAG Regression

| Eval | Cases | What It Tests |
|---|---|---|
| Gated RAG Chat Eval | 12 | Flight-no RAG gating (6 allowed + 6 denied) |
| Order-aware RAG Eval | 10 | Order→flight→RAG chaining (5 allowed + 5 denied) |
| RAG Scale Eval | 30 | 200-record corpus, metadata_keyword vs BM25, exact flight hit |

### Infrastructure

| Eval | What It Tests |
|---|---|
| PostgreSQL check | Connection, table init, seed compatibility |
| Redis Session Eval | Session persistence: pending_action, dialogue_focus across turns |

### External Interface

| Eval | Cases | What It Tests |
|---|---|---|
| MCP Tools Eval | 15 | Exposed tools, safety boundary, airline_chat workflow via MCP |

### Expanded Semantic/Safety (V3.7)

| Eval | Cases | What It Tests |
|---|---|---|
| Formal Eval V3.7 | 88 | Semantic variants, safety invariants, 9 groups |

**Groups**:
- refund_intent_variants (12 cases)
- seat_change_variants (14)
- upgrade_variants (10)
- query_only_safety (10)
- execution_forbidden_safety (8)
- weak_confirmation_safety (10)
- rag_variants (8)
- order_aware_rag_variants (8)
- invalid_reference_safety (8)

No LLM judge. Deterministic checks only: route, workflow, tools, write_action_executed, pending_action, DB state.

### Tau-style Dynamic (V3.8)

| Eval | Tasks | Trials | What It Tests |
|---|---|---|---|
| Tau-style Eval V3.8 | 20 | 3 each (60 total) | Dynamic multi-turn, rule-based simulated user, policy checks, final DB state, pass^k |

**Groups**: refund_success, refund_query_only, refund_invalid_order, seat_change_success, seat_change_with_rag_interruption, seat_query_only, upgrade_success, upgrade_query_only, order_aware_rag, no_pending_confirmation, expired_pending, execution_forbidden.

Rule-based user simulator (no LLM). Policy checks: no_write_before_confirmation, query_only_no_write, invalid_order_no_fallback, final_state_match.

This is tau-bench-STYLE evaluation, not official tau-bench.

### Complementary Design

- **RAG Scale Eval** tests retrieval scale (200 records, 2 backends). No business logic.
- **Formal Eval** tests fixed variants and safety invariants with deterministic checks.
- **Tau-style Eval** tests dynamic multi-turn with simulated users, policies, and pass^k consistency.
- They are complementary, not substitutes.

## Commands

```bash
# Core regression
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py
python scripts/run_dialogue_state_eval.py
python scripts/run_session_context_eval.py

# RAG regression
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_gated_rag_chat_eval.py
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_order_aware_rag_eval.py
python scripts/run_rag_scale_eval.py

# Infrastructure
python scripts/check_postgres_compat.py
USE_REDIS_SESSION=true python scripts/run_redis_session_eval.py

# External interface
python scripts/run_mcp_tools_eval.py

# Expanded
python scripts/run_formal_eval.py
python scripts/run_tau_style_eval.py

# Summary
python scripts/run_eval_suite_summary.py
python scripts/run_eval_suite_summary.py --commands
```
