# EvoToolAgent Architecture

> Generated: 2026-05-24
> Version: V2.4 + RAG

---

## Overview

EvoToolAgent is an airline customer-service LLM agent with two orthogonal information channels:

1. **Structured business state** — orders, seats, refunds, upgrades managed through SQL database and deterministic tool execution.
2. **Unstructured flight knowledge** — offline PDF-based RAG for meal service, baggage rules, aircraft types, delay policies, upgrade notes, and route information.

---

## System Architecture

```
                         POST /chat                           POST /rag/query
                             |                                     |
                             v                                     v
              AirlineCustomerServiceRuntime               app/rag/* package
              (airline_runtime.py)                        (pdf_loader, chunker,
                   |                                       flight_retriever,
         +---------+---------+                             answer_builder)
         |         |         |                                    |
    input_    intent_    scenario_                          data/rag_index/
    normalizer router    planner                            flight_chunks.json
         |         |         |                                    |
         +----+----+    order_                             data/rag_sources/
              |       resolver                             flight_knowledge_20.{json,md,pdf}
         task_gateway      |
              |       executor.py
         pending_      policy_checker
         manager
            
              |
         Trace + TraceStep
         (trace.py)
```

---

## Component Layers

### 1. Core Runtime (app/agent/)

The `/chat` request path: `input_normalizer` → `task_gateway` → `intent_router` → `pending_manager` → `order_resolver` → `executor` → `policy_checker` → `scenario_planner` → `plan_executor` → `seat_change_workflow` → `trace`.

Does NOT participate in RAG.

### 2. Business Tools (app/tools/)

- `order_tool.py` — get_order_info, cancel_order
- `flight_tool.py` — get_flight_info
- `seat_tool.py` — get_seat_map, change_seat
- `refund_tool.py` — calculate_refund
- `upgrade_tool.py` — check_upgrade_eligibility, get_upgrade_options, execute_upgrade
- `user_tool.py` — get_user_info

### 3. RAG Module (app/rag/) — NEW

| File | Responsibility |
|------|---------------|
| `pdf_loader.py` | Read PDF into page dicts |
| `chunker.py` | Split pages into per-flight chunks |
| `flight_retriever.py` | Keyword/BM25-style search |
| `answer_builder.py` | Build answer from retrieved chunks |

The RAG module is standalone:
- No dependency on `/chat` runtime.
- No vector DB (keyword scoring only).
- No Mem0.
- No Chroma/Qdrant.
- Independent API at `POST /rag/query`.

### 4. API Layer (app/api/)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/chat` | POST | Main agent conversation |
| `/tools/call` | POST | Direct tool invocation |
| `/traces/{id}` | GET | Trace record query |
| `/rag/query` | POST | Offline flight knowledge RAG query |

### 5. Evaluation (app/eval/)

Two eval paths:

| Runner | Runtime Used | Status |
|--------|-------------|--------|
| `scripts/run_smoke_eval.py` | `AirlineCustomerServiceRuntime.handle_message()` | Active (V2.4) |
| `app/eval/runtime_runner.py` | `AirlineCustomerServiceRuntime.handle_message()` | New |
| `scripts/run_eval.py` → `app/eval/runner.py` | `loop.py` (legacy LLM loop) | Legacy |
| `scripts/run_rag_eval.py` | Direct `app/rag/*` function calls | New |

---

## Offline Flight Knowledge RAG

### Purpose

Business tools handle **structured state** (order/seat/refund/upgrade).  
Offline PDF RAG handles **unstructured flight knowledge** (meal, baggage, aircraft, cabin service, route info).

### What it is NOT

- NOT real-time flight API integration.
- NOT live internet search.
- NOT web crawling.
- NOT Mem0 RAG.
- NOT vector database search.

### Data Source

`data/rag_sources/flight_knowledge_20.json` — 20 simulated flight records covering:
- 5 Shanghai → Beijing flights
- 3 Beijing → Shanghai flights
- 9 other city pairs (Guangzhou, Shenzhen, Chengdu, Xi'an, Kunming, Harbin)
- 3+ flights with delay-policy-heavy notes
- 3+ flights with no meal service
- 3+ flights with business/premium economy upgrade notes

### Retrieval Method

Keyword/BM25-style lexical scoring with:
- Exact flight_no match: +10 bonus
- Route keywords: +3 per match
- Domain terms (meal, baggage, aircraft, delay, upgrade): +1.5 to +2.5 per match
- Word overlap: +0.5 per common word

No embeddings. No vector search.

### API

```
POST /rag/query
{
  "query": "MU201 有餐食吗",
  "top_k": 3
}
```

Response includes answer text, source citations (source_file, page, chunk_id), and retrieved chunk details.

### Example Questions

- "MU201 有什么信息"
- "MU201 有餐食吗"
- "MU201 行李能带多少"
- "有哪些上海到北京的航班"
- "哪些航班可以升舱到商务舱"
- "ZZ999 有什么信息" (expect: not found)
- "MU801 延误了怎么办"

---

## Data Flow per Component

### /chat (structured business)

```
User → ChatRequest → AirlineCustomerServiceRuntime.handle_message()
→ normalized_input → task_gateway → intent_router → dispatch
→ order_resolver → executor → tools → policy_checker
→ answer_generator → ChatResponse
```

### /rag/query (unstructured knowledge)

```
User → RAGQueryRequest → retriever.search_flight_docs()
→ chunk_index (JSON) → answer_builder.build_rag_answer()
→ RAGQueryResponse (with sources)
```

---

## LLM Router (experimental)

A lightweight LLM-based message classifier routes user queries into one of five capabilities:

| Route | Purpose | Example |
|-------|---------|---------|
| `business_tool` | Order/seat/refund/upgrade operations | "帮我把 order_001 换到 14A" |
| `offline_flight_rag` | Flight knowledge queries | "MU201 有餐食吗" |
| `policy_rag` | Policy/rules questions | "商务舱和高级经济舱有什么区别" |
| `general_chat` | Greetings, thanks, chitchat | "你好" |
| `clarification` | Ambiguous, missing context | "这趟航班能带多少行李" |

### Architecture

```
POST /routing/dry-run  (app/api/routing.py)
        │
        v
route_message_dry_run()  (app/routing/llm_router.py)
        │
        ├── LLM classify (DeepSeek, temperature=0)
        │     └── fallback → regex-based keyword routing
        │
        v
RouterDecision {route, workflow, confidence, is_write_action, ...}
```

### Key rules

- `is_write_action=true` for state-changing operations ("取消", "换到", "升到")
- `requires_confirmation=true` for all write actions
- `missing_fields` populated when context is insufficient
- Router classifies only — it does NOT execute tools or call RAG

### Current status: dry-run phase

The router is **dry-run only**. It classifies messages via `POST /routing/dry-run` but does not control where requests are sent. The `/chat` endpoint still uses its own `task_gateway → intent_router` chain.

### Future integration plan

1. **Dry-run** (current) — classifier available for testing
2. **Shadow mode** — router runs alongside `/chat`, outputs compared but not enforced
3. **Gated integration** — `AirlineCustomerServiceRuntime` delegates to router for initial classification

This router does NOT replace `task_gateway` or `intent_router` yet.
