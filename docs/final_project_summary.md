# EvoToolAgent — Final Project Summary (V2.9)

## Project Positioning

EvoToolAgent is an **observable and evaluable** airline customer-service Tool-use Agent Runtime.
It is designed as a research/portfolio project demonstrating:

- LLM Agent architecture with tool-use, routing, and safety mechanisms
- Comprehensive evaluation harness with trace + state verification
- Incremental feature integration with safety gating (Shadow → Gated RAG)

## Architecture

```
business runtime + pending confirmation + trace + eval harness
    + offline PDF RAG + shadow router + gated RAG V1
```

## Implemented Capabilities

| Layer | Capabilities |
|-------|-------------|
| Business Runtime | Order, flight, seat, refund, cancel, upgrade via 6 registered tools |
| Safety | Pending-confirmation for all state-changing operations |
| Observability | Trace system (route, tools, pending, write, shadow, RAG, latency) |
| Eval Harness | Smoke eval 17/17, routing eval 56/60, RAG eval 56/56, business eval 124/140 |
| Offline RAG | PDF-based flight knowledge (meal, baggage, aircraft, delay, upgrade). 20 flights. |
| Shadow Router | Fast-rule → LLM → regex pipeline. 15/15 cases, 0 timeouts, avg 0.3ms latency. |
| Gated RAG V1 | Explicit flight_no knowledge queries handled in /chat via 12-condition safety gate. 12/12 eval. |

## What Gated RAG V1 Handles

Only messages with **explicit flight_no + knowledge query** and no business signals:

- `MU201 有餐食吗` → RAG answer about meal service
- `MU801 延误了怎么办` → RAG answer about delay policy

## What Gated RAG V1 Does NOT Handle (by design)

- Order-based queries (`order_001 有餐食吗`) — future V2
- Pronoun/context queries (`这趟航班能带多少行李`) — future V2
- Write actions (seat change, cancel, upgrade) — never
- Policy comparison (`商务舱和高级经济舱有什么区别`) — future policy RAG
- Flights not in RAG index (`MU001`) — falls through to business flow

## Not Implemented

- Real-time flight data lookup
- Order-aware RAG chaining (order_id → flight_no → RAG)
- Policy RAG integrated into /chat
- Vector DB / semantic search
- Production deployment (PostgreSQL, Redis, Docker verified end-to-end)
- Authentication, rate limiting, CI/CD

## Why This Is Safe

1. **RAG cannot write state** — `_dispatch_rag_gated` returns `write_action_executed: false`, `intent_level: query_only`
2. **RAG cannot handle dangerous actions** — Gate blocks `is_write_action=true`, pure confirmation, and pending_action in session
3. **Gate rejects all order/pronoun/write/pending cases** — 12 explicit conditions deny ambiguous or dangerous messages
4. **Shadow Router is observational** — Never affects real /chat routing
5. **Trace is isolated** — Independent DB session, failures don't affect /chat
6. **Default is safe** — All RAG and shadow flags default to `false`

## Eval Status (V2.9)

| Eval | Cases | Result |
|------|-------|--------|
| Smoke | 17 | 17/17 |
| Gated RAG Chat | 12 | 12/12 |
| Shadow Router | 15 | 15/15 shadow success, 0 timeouts |
| RAG (V2.7) | 56 | 56/56 |
| Routing (V2.7) | 60 | 56/60 |

## Key Files

| File | Purpose |
|------|---------|
| `app/agent/airline_runtime.py` | Main /chat runtime with Shadow + Gated RAG integration |
| `app/routing/rag_gate.py` | 12-condition safety gate for RAG V1 |
| `app/routing/fast_shadow_router.py` | Deterministic fast-rule routing (9 categories) |
| `app/routing/llm_router.py` | LLM router with fast-rule → LLM → regex pipeline |
| `app/rag/flight_retriever.py` | Keyword-based flight document search |
| `app/rag/answer_builder.py` | Focused RAG answer generation with validation |
| `scripts/run_gated_rag_chat_eval.py` | Gated RAG integration eval |
| `scripts/run_shadow_router_eval.py` | Shadow Router eval with full metrics |
| `scripts/run_smoke_eval.py` | Core business path smoke test |
| `docs/gated_rag_v1.md` | Full gating rules and examples |
| `docs/demo_commands.md` | Step-by-step demo instructions |
| `docs/current_capabilities.md` | Full capability matrix |
