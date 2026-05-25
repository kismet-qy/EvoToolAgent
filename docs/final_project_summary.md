# EvoToolAgent — Final Project Summary

> Version: V3.0-final | Updated: 2026-05-25

---

## 1. Project Positioning

EvoToolAgent is an **observable and evaluable** airline customer-service Tool-use Agent Runtime.
It demonstrates:

- LLM Agent architecture with deterministic routing, tool-use, and safety gating
- Comprehensive evaluation harness with trace + state verification
- Incremental feature integration via safety-gated observation (Shadow → Gated RAG → Scale-up)
- Pluggable retriever abstraction supporting metadata-keyword and BM25 backends

## 2. Core Architecture

```
/chat business runtime + pending confirmation + trace system + eval harness
    + offline PDF RAG + shadow router + gated RAG V1 + RAG scale-up V1
```

### Layer Map

| Layer | Component | Role |
|-------|-----------|------|
| Input | `input_normalizer` | Extract domain, action_type, entities |
| Routing | `task_gateway` + `intent_router` | Deterministic route classification |
| Safety | `pending_manager` + `policy_checker` | Two-phase confirmation for writes |
| Resolution | `order_resolver` | 8-level order reference priority chain |
| Execution | `executor` + 6 tools | Tool calls with hard gate on state changes |
| Verification | `seat_change_workflow` | Post-write DB state assertion |
| Observability | `trace` system | Per-turn structured audit records |
| Knowledge | offline RAG | Keyword-based flight document retrieval |
| Shadow | fast-rule → LLM → regex router | Observational route classification |
| Gating | `rag_gate` | 12-condition safety gate for RAG in /chat |
| Retrieval | `retrievers` | Plugable metadata_keyword + BM25 backends |
| Evaluation | `eval/` harness | 4-layer checks: text → trace → pending → DB |

## 3. Implemented Capabilities

### Business Runtime
- Order query, flight query, seat list, seat change, refund inquiry, cancel, upgrade inquiry, upgrade execution
- 6 registered tools: user, order, flight, seat, refund, upgrade
- All state-changing operations require pending-confirmation

### Safety
- Pending-confirmation two-phase mechanism for all writes
- Policy checker validates 5-6 business rules before execution
- Executor hard gate: only `execute` intent allows state-modifying tools

### Observability
- Per-turn trace records: normalized_input, route_decision, tools, pending_action, write_action, shadow, RAG, latency
- Independent DB session — trace failure never affects /chat
- Queryable via `GET /traces/{trace_id}`

### Evaluation Harness
- tau-bench-style: DB reset/seed → multi-turn → trace_id → 4-layer checks
- Smoke eval: 17/17 core business paths
- Trace checker: forbidden_tools_before_confirm, expected_tools_after_confirm
- State verifier: DB final state assertion (seat, refund, upgrade)

### RAG
- Standalone offline flight knowledge: `POST /rag/query`
- Gated RAG V1: explicit flight_no knowledge queries in `/chat` via 12-condition gate
- Order-aware RAG V2: order_id → flight_no → RAG chaining via 7-condition gate
- RAG scale-up V1: 200 synthetic records with metadata_keyword and BM25 backends
- Answer builder with field-aware focus detection, validation, and deterministic refinement

### Shadow Router
- Fast-rule → LLM → regex pipeline, observational only
- 9 fast-rule categories, 0 LLM timeouts, avg 0.3ms latency
- Compatibility-aware agreement logic (action_prepare, pending_action)

## 4. Final Validated Metrics

| Eval | Cases | Result | Notes |
|------|-------|--------|-------|
| Smoke Eval | 17 | **17/17** | Core business paths, trace + state verification |
| Gated RAG Chat Eval | 12 | **12/12** | 6 allowed + 6 denied, all gating correct |
| Order-aware RAG V2 Eval | 10 | **TBD** | 5 allowed + 5 denied, order→flight→RAG |
| RAG Scale Eval (meta) | 30 | **29/30** | Exact flight hit 14/14 |
| RAG Scale Eval (bm25) | 30 | **29/30** | Exact flight hit 14/14 |
| RAG Eval (V2.7) | 56 | **56/56** | Keyword retrieval accuracy |
| Routing Eval (V2.7) | 60 | **56/60** | Route classification accuracy |
| Shadow Router | 15 | **15/15** | Shadow success, 0 timeouts |

## 5. Known Boundaries

### What this project IS
- A complete Agent runtime with deterministic routing, safety gates, and evaluation
- A demonstration of incremental safety-gated feature integration
- A scale-up simulation with 200 synthetic flight records

### What this project is NOT
- Real-time flight data lookup
- Production-deployed customer service system
- Production-scale knowledge base (RAG corpus is synthetic, 20 + 200 records)
- Full vector/semantic search (metadata + BM25 keyword retrieval only)

### Intentionally Not Implemented (Yet)
- ~~Order-aware RAG~~ → **Implemented V2.10** (see `docs/order_aware_rag_v2.md`)
- Policy RAG integrated into /chat (planned, rules explanation only)
- Embedding/vector DB retrieval (planned for larger unstructured policy documents)
- PostgreSQL/Redis/Docker production verification (code ready, needs env)
- Authentication, rate limiting, CI/CD (production hardening)

## 6. Safety Guarantees

1. RAG cannot write state — returns `write_action_executed: false`, `intent_level: query_only`
2. V1 RAG gate blocks all orders, pronouns, writes, confirmations, and pending cases (12 conditions)
3. V2 order-aware RAG gate adds 7 conditions for safe order_id-based knowledge queries
4. Shadow Router is observational only — never affects real routing
5. Trace is isolated — independent DB session
6. All gating flags default to `false` for safety
7. Business writes always require pending-confirmation two-phase

## 7. Key Files

| File | Purpose |
|------|---------|
| `app/agent/airline_runtime.py` | Main /chat runtime with Shadow + Gated RAG |
| `app/routing/rag_gate.py` | 12-condition safety gate for RAG V1 |
| `app/routing/fast_shadow_router.py` | Deterministic fast-rule routing (9 categories) |
| `app/routing/llm_router.py` | LLM router: fast-rule → LLM → regex |
| `app/rag/retrievers.py` | Retriever abstraction: metadata_keyword + BM25 |
| `app/rag/flight_retriever.py` | Keyword-based flight document search |
| `app/rag/answer_builder.py` | Focused RAG answer with validation + refinement |
| `app/eval/trace_checker.py` | Trace tool-call safety verification |
| `app/eval/state_verifier.py` | DB final state assertion |
| `scripts/run_smoke_eval.py` | Smoke eval (17 cases) |
| `scripts/run_gated_rag_chat_eval.py` | Gated RAG integration eval (12 cases) |
| `scripts/run_order_aware_rag_eval.py` | Order-aware RAG V2 eval (10 cases) |
| `scripts/run_rag_scale_eval.py` | RAG scale eval (30 cases, 2 backends) |
| `scripts/run_shadow_router_eval.py` | Shadow Router eval (15 cases) |
| `docs/gated_rag_v1.md` | Full gating rules and examples |
| `docs/current_capabilities.md` | Full capability matrix |
| `docs/demo_commands.md` | Step-by-step demo instructions |
