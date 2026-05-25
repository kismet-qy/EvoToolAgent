# Current Capabilities Matrix

## Implemented

| Capability | Status | Entry Point | Notes |
|-----------|--------|-------------|-------|
| /chat business runtime | **implemented** | `POST /chat` | Order, flight, seat, refund, cancel, upgrade via tool registry |
| Pending confirmation | **implemented** | `POST /chat` | Two-phase safety: prepare → confirm for seat/cancel/upgrade writes |
| Trace system | **implemented** | `GET /traces/{trace_id}` | Per-turn trace: route, tools, pending, write, shadow, RAG, latency |
| Offline PDF RAG | **implemented** | `POST /rag/query` | Flight knowledge only (meal, baggage, aircraft, delay, upgrade). 20 flights. |
| RAG eval | **implemented** | `scripts/run_rag_eval.py` | 56/56 (V2.7) — keyword retrieval accuracy |
| Shadow Router | **implemented** | `/chat` diagnostics | Observational only. Fast-rule → LLM → regex. 15/15 with 0 timeouts. |
| Gated RAG V1 | **implemented** | `POST /chat` | Explicit flight_no knowledge queries only. 12-condition safety gate. |
| Gated RAG eval | **implemented** | `scripts/run_gated_rag_chat_eval.py` | 12/12 — 6 allowed + 6 denied |
| Smoke eval | **implemented** | `scripts/run_smoke_eval.py` | 17/17 — core business paths |
| Routing eval | **implemented** | `scripts/run_eval_suite_v2_7.py` | 56/60 — route classification accuracy |
| Business eval (baseline) | **implemented** | `scripts/run_eval.py` | 124/140 — full business scenarios |
| Seat change workflow | **implemented** | `POST /chat` | Full lifecycle: query → select → confirm → execute → verify |
| Seat post-write verification | **implemented** | `POST /chat` | DB state assertion after seat change |
| Policy retriever | **implemented** | `app/knowledge/` | Keyword-based policy rule retrieval for grounding |
| Session store | **implemented** | `app/session/` | Memory (local) + Redis (code ready) |
| Database (SQLite) | **implemented** | SQLAlchemy async | Local dev verified, PostgreSQL code ready |
| Input normalizer | **implemented** | `app/agent/input_normalizer.py` | Domain, action_type, entity extraction |

## Planned (Future)

| Capability | Status | Notes |
|-----------|--------|-------|
| Order-aware RAG | **planned** | `order_id` → `flight_no` → RAG chaining |
| Policy RAG in /chat | **planned** | Explain rules only, not execute |
| Vector DB / embeddings | **planned** | Replace keyword search with semantic search |
| Real-time flight data | **not planned** | Requires external API integration |
| PostgreSQL production | **planned** | Code ready, needs local Docker verification |
| Redis production | **planned** | Code ready, needs local Docker verification |
| Docker Compose | **planned** | Config ready, needs end-to-end verification |
| Agent trace visualization | **planned** | Frontend UI for trace steps |
| tau-bench integration | **planned** | Standard eval framework alignment |
| Multi-user isolation | **future** | Currently shared data, no tenant isolation |
| Authentication / rate limiting | **future** | Production hardening |
| CI/CD pipeline | **future** | Automated testing |
| SOP module integration | **future** | Currently experimental, not in main flow |
| Mem0 production use | **future** | Currently basic dictionary storage |
