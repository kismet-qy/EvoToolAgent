# Current Capabilities Matrix

## Implemented

| Capability | Status | Entry Point | Evaluation | Notes |
|-----------|--------|-------------|------------|-------|
| /chat business runtime | **implemented** | `POST /chat` | Smoke 17/17 | Order, flight, seat, refund, cancel, upgrade via 6 tools |
| Pending confirmation | **implemented** | `POST /chat` | Smoke trace check | Two-phase: prepare → confirm for all writes |
| Trace system | **implemented** | `GET /traces/{trace_id}` | Harness layer 2-4 | Route, tools, pending, write, shadow, RAG, latency |
| Eval harness | **implemented** | `scripts/run_smoke_eval.py` | 4-layer check | Text → trace → pending → DB state |
| Offline PDF RAG | **implemented** | `POST /rag/query` | RAG eval 56/56 | 20-record demo + 200-record scale demo |
| RAG retriever abstraction | **implemented** | `app/rag/retrievers.py` | Scale eval | metadata_keyword (default) + BM25 |
| RAG scale-up V1 | **implemented** | `scripts/run_rag_scale_eval.py` | 29/30 (both backends) | 200 synthetic records, exact hit 14/14 |
| Gated RAG V1 | **implemented** | `POST /chat` | Gated RAG eval 12/12 | 12-condition gate, explicit flight_no only |
| Order-aware RAG V2 | **implemented** | `POST /chat` | Order RAG eval 10 cases | order_id → flight_no → RAG chaining |
| Shadow Router | **implemented** | `/chat` diagnostics | Shadow eval 15/15 | Fast-rule → LLM → regex, 0 timeouts |
| Smoke eval | **implemented** | `scripts/run_smoke_eval.py` | 17/17 | Core business paths |
| Routing eval | **implemented** | `scripts/run_eval_suite_v2_7.py` | 56/60 | Route classification accuracy |
| Business eval (baseline) | **implemented** | `scripts/run_eval.py` | 124/140 | Full business scenarios |
| RAG eval (V2.7) | **implemented** | `scripts/run_eval_suite_v2_7.py` | 56/56 | Keyword retrieval accuracy |
| Seat change workflow | **implemented** | `POST /chat` | State verifier | query → select → confirm → execute → verify |
| Post-write verification | **implemented** | `POST /chat` | State verifier | DB assertion after seat change |
| Policy retriever | **implemented** | `app/knowledge/` | — | Keyword-based rule retrieval for grounding |
| Session store | **implemented** | `app/session/` | — | Memory (local) + Redis (code ready) |
| Database (SQLite) | **implemented** | SQLAlchemy async | — | PostgreSQL code ready |
| Input normalizer | **implemented** | `app/agent/` | — | Domain, action_type, entity extraction |

## Planned (Future)

| Capability | Status | Notes |
|-----------|--------|-------|
| Order-aware RAG | **implemented** | `order_id` → `flight_no` → RAG chaining (V2.10) |
| Policy RAG in /chat | **planned** | Explain rules only, not execute |
| Vector DB / embeddings | **planned** | For larger unstructured policy documents |
| PostgreSQL production | **planned** | Code ready, needs local Docker verification |
| Redis production | **planned** | Code ready, needs local Docker verification |
| Docker Compose | **planned** | Config ready, needs end-to-end verification |
| Agent trace visualization | **planned** | Frontend UI for trace steps |
| tau-bench integration | **planned** | Standard eval framework alignment |
| Real-time flight data | **not planned** | Requires external API integration |
| Multi-user isolation | **future** | Currently shared data |
| Authentication / rate limiting | **future** | Production hardening |
| CI/CD pipeline | **future** | Automated testing |
