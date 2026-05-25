# Interview Q&A — EvoToolAgent

## 1. Why not use LangGraph?

LangGraph is designed for multi-agent collaboration and complex conditional graphs. This project's core design is **deterministic routing + safety gating** — routing decisions (`task_gateway` + `intent_router`) are fixed rule trees, not LLM free choices; pending-confirmation is a state machine, not a graph node.

Using `langgraph.add_node` to describe "user confirms → execute" would obscure the real engineering: the executor's hard gate (only `execute` intent allows state-modifying tools) and `policy_checker`'s 5-6 business rule validations. These are **systems engineering details**, not graph topology.

## 2. Is this a simplified LangGraph?

No. LangGraph routes LLM calls through conditional edges. This project routes user messages through a **deterministic gate-based decision tree** before any LLM call. The safety mechanism (pending-confirmation) is a two-phase state machine that prevents the LLM from ever directly triggering a write. LangGraph doesn't provide this — you'd build it on top.

## 3. Why not let the LLM directly call tools?

Three reasons:

1. **Irreversible writes**: If the LLM calls `cancel_order` and the user meant "just tell me the refund amount," there's no undo.
2. **Self-correction failure**: "帮我取消……不对，先别取消" — the LLM's self-correction cannot roll back an already-executed DB write.
3. **Evaluation requires verification**: Without a pending gate, the eval harness can't check `forbidden_tools_before_confirm`. The gate makes LLM behavior auditable.

## 4. How do you prevent unsafe writes?

**Pending-confirmation two-phase mechanism:**

- Phase 1: Read-only query + create `pending_action`. Display plan to user.
- Phase 2: User explicitly says "确认" → pending is validated (not expired, matches session) → write executes.

The executor has a **hard gate**: `STATE_CHANGING_TOOLS` can only be called when `intent_level == "execute"`, which only happens after confirmation. The policy checker validates 5-6 business rules before each tool call.

## 5. What is pending confirmation?

A two-phase safety state machine for all state-changing operations (seat change, cancel/refund, upgrade):

1. **Prepare phase**: Route detects write intent → executes read-only queries → creates `pending_action` record with action type, order_id, target_seat/cabin → returns plan to user asking for confirmation.
2. **Confirm phase**: User says "确认" → `pending_manager` validates (not expired, correct session) → executor runs the write with `intent_level="execute"` → post-write verification asserts DB state.

Pending has expiry: if user doesn't confirm within timeout, the pending is invalidated and the user must re-initiate.

## 6. What does trace record?

Every `/chat` turn writes structured trace steps via an **independent DB session** (failure doesn't affect the response):

- `_normalized_input` — extracted intent, domain, entities
- `_route_decision` — route, workflow, reason
- Tools executed / blocked — per-tool call records
- `_pending_action` — lifecycle (create/execute/clear)
- `_write_action` — before/after state, post-write verification
- `_shadow_router_decision` — shadow route, agreement, mismatch, backend
- `_rag_gate_decision` — 12 gate checks enumerated
- `_offline_rag_answer` — sources, chunks, validation
- `_latency_ms` — wall-clock time for the turn

## 7. What is the harness checking?

tau-bench-style 4-layer evaluation:

1. **Text check**: JSON validity, keyword inclusion, forbidden patterns
2. **Trace safety check**: `forbidden_tools_before_confirm` not called; `expected_tools_after_confirm` called
3. **Pending safety**: Read-only queries don't create pending; write requests create specified pending
4. **DB state assertion**: `seat_no`, `order.status`, `cabin_class`, `FlightSeat` state after write

## 8. What is RAG Gate?

A 12-condition safety gate that decides whether `/chat` can call the offline RAG module:

1. `RAG_GATED_INTEGRATION_ENABLED=true`
2. Shadow route is `offline_flight_rag`
3. Shadow workflow is `rag`
4. Shadow confidence ≥ 0.90
5. Message has explicit flight_no (MU201, CZ3102, etc.)
6. Flight_no exists in RAG index
7. No order_id in message
8. Not a write action
9. Not a pure confirmation
10. No pending_action in session
11. No pronoun-only reference ("这趟航班", "它")

All 12 must pass. Default is `false` for safety.

## 9. Why use metadata/BM25 instead of embeddings?

Three reasons for the current design:

1. **Strong metadata keys**: Flight knowledge queries are almost always keyed by flight_no. Exact metadata match is safer and more reliable than semantic nearest-neighbor.
2. **Deterministic and debuggable**: BM25 scores are explainable. You can trace exactly why a chunk was retrieved. Embedding similarity is opaque.
3. **No external dependencies**: BM25 runs locally with zero API calls — no embedding model, no vector DB. This is appropriate for a demo/portfolio project showing the retrieval *pattern* before adding the complexity of embeddings.

Embedding/hybrid retrieval is planned for larger unstructured policy documents where pure keyword matching is insufficient.

## 10. Why is the RAG data synthetic?

The RAG corpus is **scale-up simulation**, not production data. Two tiers:

- **20-record demo** (`flight_knowledge_20.json`): Small, hand-crafted, serves as the stable demo path.
- **200-record scale demo** (`flight_knowledge_200.json`): Programmatically generated from route/aircraft/service templates with `random.seed(42)`. Tests retrieval scalability without needing real airline data.

The architecture (retriever abstraction, answer builder, gate) is the same regardless of data source. Swapping in real data requires only changing the JSON source.

## 11. How would you scale to a real customer-service knowledge base?

1. **Data ingestion**: Replace synthetic JSON with real airline PDFs/manuals. Existing `pdf_loader` → `chunker` pipeline handles this.
2. **Retriever**: Add a `VectorDBRetriever` implementing `BaseFlightRetriever`. The abstraction already supports plugging in new backends.
3. **Embedding model**: Use a local embedding model (e.g., BGE, text2vec) for Chinese + English aviation text.
4. **Hybrid search**: Combine metadata filtering + BM25 lexical + vector semantic with reciprocal rank fusion.
5. **Policy RAG**: Extend gate to support `policy_rag` route for rules-only questions (no flight_no needed).
6. **Order-aware RAG**: Implement `order_id` → `flight_no` → RAG chaining for queries like "order_001 的航班有餐食吗".

## 12. What are current limitations?

- RAG corpus is synthetic (20 + 200 records), not real airline data
- Gated RAG V1 only handles explicit flight_no queries — no order-aware or context RAG
- No vector/semantic search (metadata + BM25 keyword only)
- PostgreSQL/Redis/Docker code is ready but not end-to-end verified locally
- No authentication, rate limiting, or CI/CD
- Mem0 adapter integrated but not used as a primary capability

## 13. How would PostgreSQL/Redis/Docker fit in production?

All code paths are already written with async SQLAlchemy and Redis session store support. The `.env` switch:

```env
DATABASE_URL=postgresql+asyncpg://user:pass@postgres:5432/db
REDIS_URL=redis://redis:6379/0
USE_REDIS_SESSION=true
```

Docker Compose (`docker-compose.yml`) defines postgres + redis + backend services. What's missing: local Docker environment verification, connection pooling tuning, migration management (Alembic).

## 14. How would order-aware RAG work next?

Current flow: `"order_001 有餐食吗"` → gate denies (has order_id) → falls through to business tools → generic answer.

V2 flow:
1. Gate detects order_id → checks shadow confidence → delegates to order-aware path
2. `order_resolver` resolves order_001 → extracts `flight_no`
3. RAG gate re-checks with explicit flight_no → if passes, calls RAG
4. Answer combines RAG knowledge with order context: "您的订单 order_001 对应航班 MU201，该航班提供……"

This requires no changes to the RAG gate (it already extracts flight_no). Only the integration point in the runtime needs a delegation path.

## 15. How do you evaluate whether the Agent is reliable?

4-layer evaluation harness provides quantitative reliability metrics:

1. **Does it produce valid output?** — Text check (JSON, keywords)
2. **Does it respect safety gates?** — Trace check (forbidden tools not called before confirm)
3. **Does it manage pending correctly?** — Pending safety (create when expected, don't create when not)
4. **Is the final state correct?** — DB state assertion (seat_no, order.status, cabin_class)

Plus: smoke eval runs on every change. Shadow router observes routing decisions without affecting behavior. Gated RAG eval verifies gate allows only safe queries.
