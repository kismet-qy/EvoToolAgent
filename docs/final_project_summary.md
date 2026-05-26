# EvoToolAgent — Final Project Summary

**Stable Version**: v3.3-dialogue-state-stable
**Date**: 2026-05-26

## 1. Project Positioning

EvoToolAgent is a **controlled airline customer-service Tool-use Agent Runtime**. It combines semantic routing, deterministic business workflows, offline flight knowledge RAG, pending-confirmation safety mechanism, dialogue state management, trace logging, and a multi-layer eval harness into a single Python/FastAPI application.

It demonstrates:
- LLM Agent architecture with deterministic routing, tool-use, and safety gating
- Comprehensive evaluation harness with trace + state verification
- Incremental feature integration via safety-gated observation (Shadow → Gated RAG → Scale-up)
- Dialogue state management with strong/weak/focus-matched confirmation
- Pluggable retriever abstraction supporting metadata-keyword and BM25 backends

## 2. Core Architecture

```
/chat business runtime + pending confirmation + dialogue state + trace system
    + eval harness + offline PDF RAG + shadow router + gated RAG V1/V2
```

### Layer Map

| Layer | Component | Role |
|-------|-----------|------|
| Input | `input_normalizer` | Extract domain, action_type, entities |
| Confirmation | Strong priority gate | Early return for 确认 (before all routing) |
| Routing | `task_gateway` + `intent_router` | Deterministic route classification |
| Safety | `pending_manager` + `policy_checker` | Two-phase confirmation for writes |
| Dialogue | `dialogue_state` | pending_clarification, dialogue_focus, confirmation strength |
| Resolution | `order_resolver` | 8-level order reference priority chain |
| Execution | `executor` + 6 tools | Tool calls with hard gate on state changes |
| Verification | `seat_change_workflow` | Post-write DB state assertion |
| Observability | `trace` system | Per-turn structured audit records |
| Knowledge | offline RAG | Keyword-based flight document retrieval |
| Shadow | fast-rule → LLM → regex router | Observational route classification |
| Gating | `rag_gate` | 12-condition safety gate for RAG in /chat |
| Retrieval | `retrievers` | Pluggable metadata_keyword + BM25 backends |
| Evaluation | `eval/` harness | 4-layer checks: text → trace → pending → DB |

## 3. Implemented Capabilities

### Business Runtime
- Order query, flight query, seat list, seat change, refund inquiry, cancel, upgrade inquiry, upgrade execution
- 6 registered tools: user, order, flight, seat, refund, upgrade
- All state-changing operations require pending-confirmation

### Dialogue State Manager (V3.3)
- `pending_action` — canonical schema with `created_user_turn` + `expires_after_user_turns`
- `pending_clarification` — slot-filling for missing fields
- `dialogue_focus` — pending_confirmation / non_pending_interruption / rag_answered / slot_filling
- `expired_pending_action` — consumed by strong confirmation for explicit "expired" message
- Strong confirmation (确认, 确认退票, etc.) — always executes valid pending, early return
- Weak confirmation (是的, 对, 可以) — executes only when focus is pending_confirmation
- Focus-matched action confirmation (退票, 换座, 升舱) — confirms only when focus matches workflow
- Centralized `create_pending_action()`, `normalize_pending_action()`, `is_pending_expired()`
- Atomic `set_pending_action_with_focus()` for all dangerous-prepare paths

### Safety
- Pending-confirmation two-phase mechanism for all writes
- Strong confirmation priority gate at the very beginning of handle_message
- Read-only dispatch never clears pending_action
- Expired pending returns explicit "已过期" message
- Invalid order_id never fallback to another order
- Action-intent words do not execute pending without focus match

### Observability
- Per-turn trace records: normalized_input, route_decision, tools, pending_action, write_action, shadow, RAG, dialogue_state, latency
- `_cg_debug` confirmation gate debug: pending_at_turn_start, pending_normalized, pending_expired, dialogue_focus_at_turn_start
- Independent DB session — trace failure never affects /chat
- Queryable via `GET /traces/{trace_id}`

### Evaluation Harness
- tau-bench-style: DB reset/seed → multi-turn → trace_id → 4-layer checks
- Smoke eval: 17/17 core business paths
- Session Context eval: 12/12 multi-turn session consistency
- Dialogue State eval: 10/10 weak/strong/focus-matched confirmation
- Trace checker: forbidden_tools_before_confirm, expected_tools_after_confirm
- State verifier: DB final state assertion (seat, refund, upgrade)

### RAG
- Standalone offline flight knowledge: `POST /rag/query`
- Gated RAG V1: explicit flight_no knowledge queries in `/chat`
- Order-aware RAG V2: order_id → flight_no → RAG chaining
- RAG scale-up V1: 200 synthetic records with metadata_keyword and BM25 backends

### Shadow Router
- Fast-rule → LLM → regex pipeline, observational only

## 4. Final Validated Metrics

| Eval | Cases | Result | Notes |
|------|-------|--------|-------|
| Smoke Eval | 17 | **17/17** | Core business paths, trace + state verification |
| Gated RAG Chat Eval | 12 | **12/12** | 6 allowed + 6 denied |
| Order-aware RAG Eval | 10 | **10/10** | 5 allowed + 5 denied, order→flight→RAG |
| Session Context Eval | 12 | **12/12** | Multi-turn session consistency |
| Dialogue State Eval | 10 | **10/10** | Weak/strong/focus-matched confirmation |
| RAG Scale Eval (meta) | 30 | **29/30** | Exact flight hit 14/14 |
| RAG Scale Eval (bm25) | 30 | **29/30** | Exact flight hit 14/14 |
| RAG Eval (V2.7) | 56 | **56/56** | Keyword retrieval accuracy |
| Routing Eval (V2.7) | 60 | **56/60** | Route classification accuracy |
| Shadow Router | 15 | **15/15** | Shadow success, 0 timeouts |

## 5. Known Boundaries

### What this project IS
- A complete Agent runtime with deterministic routing, safety gates, dialogue state, and evaluation
- A demonstration of incremental safety-gated feature integration
- A scale-up simulation with 200 synthetic flight records

### What this project is NOT
- Real-time flight data lookup
- Production-deployed customer service system
- Production-scale knowledge base (RAG corpus is synthetic, 20 + 200 records)
- Full vector/semantic search (metadata + BM25 keyword retrieval only)

### Intentionally Not Implemented (Yet)
- Policy RAG integrated into /chat (planned, rules explanation only)
- Embedding/vector DB retrieval (planned for larger unstructured policy documents)
- PostgreSQL/Redis/Docker production verification (code ready, needs env)
- MCP for agent-to-agent communication
- Authentication, rate limiting, CI/CD (production hardening)

## 6. Safety Guarantees

1. Dangerous writes never execute directly — always require pending confirmation
2. Strong confirmation processed first, before all routing (cannot be bypassed)
3. Weak confirmation gated by dialogue_focus (RAG interruption blocks execution)
4. Action-intent words (退票/换座/升舱) can confirm only when focus matches workflow
5. RAG cannot write state — returns `write_action_executed: false`, `intent_level: query_only`
6. Read-only dispatch never clears pending_action
7. Expired pending always returns explicit "已过期" message
8. Trace is isolated — independent DB session
9. All gating flags default to `false` for safety

## 7. Key Files

| File | Purpose |
|------|---------|
| `app/agent/airline_runtime.py` | Main /chat runtime with strong confirmation + dialogue state |
| `app/agent/dialogue_state.py` | Confirmation classification, focus resolution, focus-matched action |
| `app/agent/session_state.py` | Canonical pending schema, centralized expiration, atomic setter |
| `app/agent/pending_manager.py` | Pending lifecycle: create, expire, recover |
| `app/agent/seat_change_workflow.py` | Seat change state machine: prepare → execute → verify |
| `app/agent/intent_router.py` | Deterministic route classification |
| `app/agent/order_resolver.py` | 8-level order reference priority chain |
| `app/agent/task_gateway.py` | Pre-router gate: seat selection, confirmation, business signal |
| `app/routing/rag_gate.py` | Safety gate for RAG integration |
| `app/rag/retrievers.py` | Retriever abstraction: metadata_keyword + BM25 |
| `app/eval/trace_checker.py` | Trace tool-call safety verification |
| `app/eval/state_verifier.py` | DB final state assertion |
| `scripts/run_smoke_eval.py` | Smoke eval (17 cases) |
| `scripts/run_dialogue_state_eval.py` | Dialogue State eval (10 cases) |
| `scripts/run_session_context_eval.py` | Session Context eval (12 cases) |
| `scripts/run_gated_rag_chat_eval.py` | Gated RAG eval (12 cases) |
| `scripts/run_order_aware_rag_eval.py` | Order-aware RAG eval (10 cases) |

## 8. PostgreSQL Local Verification

SQLite is the default local DB. PostgreSQL is supported as an opt-in local verification path via `DATABASE_URL`:

```powershell
$env:DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/evotoolagent"
python scripts/check_postgres_compat.py
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py
```

Key guarantees:
- SQLite remains the default — no config change needed for local dev
- PostgreSQL uses the same SQLAlchemy models, seed data, and eval harness
- `asyncpg` is already in `requirements.txt`
- `scripts/check_postgres_compat.py` verifies connection, table init, and row counts
- `.env.postgres.example` provides a complete example configuration
- Redis is not enabled in this phase
- Docker is not part of this phase

### Redis Session Store (Phase B)

Redis stores runtime dialogue state with auto-expiry (TTL). All session fields survive JSON round-trip: `pending_action`, `expired_pending_action`, `pending_clarification`, `dialogue_focus`, `last_order_id`, `last_workflow`, `turn`.

```powershell
$env:USE_REDIS_SESSION="true"
$env:REDIS_URL="redis://localhost:6379/0"
python scripts/check_redis_session.py        # write/read/TTL/delete
python scripts/run_redis_session_eval.py      # 5 persistence cases
```

## 9. Next Phases

- [ ] PostgreSQL + Redis + Docker local full-chain verification
- [ ] MCP for agent-to-agent communication
- [ ] Policy RAG in /chat (rules explanation)
- [ ] Embedding / vector retrieval for larger unstructured policy documents
- [ ] Agent trace visualization panel
- [ ] tau-bench standard eval integration
- [ ] Production hardening: auth, rate limiting, monitoring, CI/CD
