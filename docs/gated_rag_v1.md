# Gated RAG Integration V1

## Overview

Gated RAG V1 is a safety-gated integration of offline flight knowledge RAG into the `/chat`
endpoint. It uses the Shadow Router's classification to decide whether a message qualifies
for RAG handling, then applies 12 explicit safety checks before allowing RAG execution.

## How It Works

1. **Shadow Router** classifies every message into a route (`offline_flight_rag` / `business_tool` / `general_chat` / `clarification`).
2. **RAG Gate** (`app/routing/rag_gate.py`) checks 12 conditions. ALL must pass.
3. If allowed, `/chat` calls the offline RAG module directly and returns the answer.
4. If denied, `/chat` follows the normal business routing (unchanged).

## Configuration

```bash
# .env
ROUTER_SHADOW_ENABLED=true          # Required — Shadow Router must be on
ROUTER_SHADOW_TIMEOUT_MS=1500       # Shadow Router LLM timeout
RAG_GATED_INTEGRATION_ENABLED=true  # Enable Gated RAG V1
```

All default to `false` for safety.

## Gate Checks (12 conditions)

| # | Check | Description |
|---|-------|-------------|
| 1 | `enabled` | `RAG_GATED_INTEGRATION_ENABLED=true` |
| 2 | `shadow_route_is_rag` | Shadow Router classified as `offline_flight_rag` |
| 3 | `workflow_is_rag` | Shadow Router classified workflow as `rag` |
| 4 | `confidence_ok` | Shadow Router confidence >= 0.90 |
| 5 | `has_explicit_flight_no` | Message contains explicit flight_no (MU201, CZ3102, etc.) |
| 6 | `flight_no_exists_in_rag_index` | Flight_no exists in `data/rag_index/flight_chunks.json` |
| 7 | `no_order_id` | Message does NOT contain `order_\w+` |
| 8 | `not_write_action` | Shadow Router did NOT classify as write action |
| 9 | `not_confirmation` | Message is NOT a pure confirmation ("确认", "确定") |
| 10 | `no_pending_action` | Session has no pending_action |
| 11 | `no_pronoun_reference` | No demonstrative/pronoun reference ("这趟航班", "它", etc.) |

All conditions appear in `gate_checks` in the response and trace for full transparency.

## Allowed Examples (V1)

These messages pass all 12 gate conditions and return RAG answers:

| Message | Flight No | RAG Topic |
|---------|-----------|-----------|
| `MU201 有餐食吗` | MU201 | meal |
| `MU201 行李能带多少` | MU201 | baggage |
| `MU201 是什么机型` | MU201 | aircraft |
| `MU201 几点起飞` | MU201 | departure time |
| `MU203 升舱多少钱` | MU203 | upgrade cost |
| `MU801 延误了怎么办` | MU801 | delay policy |

## Denied Examples (V1)

These messages fail at least one gate condition and fall through to normal `/chat` behavior:

| Message | Failing Check(s) | Reason |
|---------|-----------------|--------|
| `order_001 有餐食吗` | `no_order_id` | Contains order_id |
| `这趟航班能带多少行李` | `no_pronoun_reference` | Demonstrative without explicit flight_no |
| `帮我把 order_001 换到 14A` | `not_write_action`, `no_order_id` | Write action with order_id |
| `确认` | `not_confirmation` | Pure confirmation |
| `我要退票` | `not_write_action` | Write intent without order |
| `商务舱和高级经济舱有什么区别` | `shadow_route_is_rag` | Shadow routes to policy_rag, not offline_flight_rag |
| `MU001 航班信息` | `flight_no_exists_in_rag_index` | MU001 not in RAG index (only MU201-MU802 exist) |

## Safety Guarantees

- RAG path does **not** execute any business tools
- RAG path does **not** create or modify `pending_action`
- RAG path does **not** modify the order database
- RAG path returns `write_action_executed: false` and `intent_level: query_only`
- Gate denies if session has a pending_action (avoids state conflicts)

## Trace Steps

When the RAG gate is evaluated, two trace steps are written:

- `_rag_gate_decision` — gate result with all 12 checks enumerated
- `_offline_rag_answer` — RAG sources, chunks, validation (only if gate passed)

## Response Diagnostics

When enabled, the `/chat` response includes:

```json
{
  "rag_integration_mode": "gated_v1",
  "rag_gate_enabled": true,
  "rag_gate_allowed": true,
  "rag_gate_reason": "all gates passed for flight_no=MU201",
  "rag_gate_target_flight_no": "MU201",
  "rag_sources": [...],
  "rag_retrieved_chunk_ids": [...],
  "rag_answer_validation": {...}
}
```

## Retriever Backend

Gated RAG V1 uses the default retriever (`RAG_RETRIEVER_BACKEND=metadata_keyword`) configured in `.env`.
The retriever abstraction (`app/rag/retrievers.py`) supports pluggable backends:

| Backend | Description |
|---------|-------------|
| `metadata_keyword` | Metadata pre-filtering + domain keyword scoring (default) |
| `bm25` | Local BM25 with flight_no pre-filtering, no external dependencies |

## Future (V2+)

- ~~Order-aware RAG: `order_id` → `flight_no` → RAG chaining~~ → **Implemented in V2.10** (see [order_aware_rag_v2.md](order_aware_rag_v2.md))
- Policy RAG: explain rules (e.g. "退票规则是什么") without requiring order context
- Pronoun/context RAG: resolve "这趟航班" from session context
- Semantic/vector search for larger unstructured policy documents
