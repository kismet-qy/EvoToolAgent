# Order-aware RAG V2

## Overview

Order-aware RAG V2 extends the Gated RAG integration to support `order_id`-based knowledge
queries. When a user asks a query-only knowledge question with an explicit `order_id` (e.g.
"order_001 有餐食吗"), the system resolves the order to its flight_no and then calls the
offline RAG pipeline with that flight_no.

This is an incremental addition to Gated RAG V1 — it does NOT modify existing V1 behavior
for direct flight_no queries.

## How It Works

1. User sends a message with explicit `order_id` (e.g. `order_001 有餐食吗`)
2. **Order-aware RAG Gate** (`app/routing/rag_gate.py:should_route_order_to_rag()`) checks
   7 conditions. ALL must pass.
3. If allowed, the runtime resolves `order_id` → `flight_id` → `flight_no` via
   `get_order_info` and `get_flight_info` tools.
4. If resolution succeeds and the flight_no exists in the RAG index, RAG is called with
   the resolved flight_no.
5. The answer includes the order_id, resolved flight_no, and knowledge source.

## Configuration

Same as Gated RAG V1:

```bash
# .env
RAG_GATED_INTEGRATION_ENABLED=true
```

No additional config flags needed. Order-aware RAG V2 activates automatically when
Gated RAG is enabled and an order_id-based knowledge query is detected.

## Gate Checks (7 conditions)

| # | Check | Description |
|---|-------|-------------|
| 1 | `enabled` | `RAG_GATED_INTEGRATION_ENABLED=true` |
| 2 | `has_order_id` | Message contains explicit `order_\w+` |
| 3 | `query_only` | Message is NOT an execution request |
| 4 | `not_write_action` | Message does NOT contain write keywords (退票, 取消, 换座, 升到, etc.) |
| 5 | `not_confirmation` | Message is NOT a pure confirmation ("确认", "确定") |
| 6 | `no_pending_action` | Session has no pending_action |
| 7 | `has_knowledge_focus` | Message asks about flight knowledge (餐食, 行李, 机型, 延误, 升舱, etc.) |

All conditions appear in `gate_checks` in the response and trace.

## Supported Queries (V2)

| Message | Order | Resolves To | Knowledge Focus |
|---------|-------|-------------|-----------------|
| `order_001 有餐食吗` | order_001 | MU001 | meal |
| `order_001 行李能带多少` | order_001 | MU001 | baggage |
| `order_001 是什么机型` | order_001 | MU001 | aircraft |
| `order_001 延误了怎么办` | order_001 | MU001 | delay |
| `order_001 有餐食吗？如果能查到就告诉我餐食内容，不要帮我办理任何操作。` | order_001 | MU001 | meal |

## Intentionally Denied (V2)

| Message | Reason |
|---------|--------|
| `帮我取消 order_001` | Write action keyword (取消) |
| `帮我把 order_001 换到 14A` | Write action keyword (换到) |
| `order_001 退票能退多少钱` | Write action keyword (退票) |
| `确认` | Pure confirmation |
| `order_999 有餐食吗` | Order does not exist → safe answer, no fallback |
| `这趟航班有餐食吗` | No explicit order_id (pronoun-only, planned for future) |
| `我的航班能带多少行李` | No explicit order_id (implicit, planned for future) |
| `查 order_001 的航班，再告诉我 MU201 有没有餐食` | Mixed multi-intent (planned for future) |

## Order → Flight Resolution Path

1. `should_route_order_to_rag()` confirms all gate checks pass
2. Runtime calls `get_order_info(order_id=order_001)` → returns `flight_id="flight_001"`
3. Runtime calls `get_flight_info(flight_id="flight_001")` → returns `flight_no="MU001"`
4. RAG index lookup: `_flight_no_in_rag_index("MU001")` → `True` (MU001 was added to the RAG corpus)
5. RAG query: `"MU001 order_001 有餐食吗"` → returns focused answer

If the order does not exist, the original business error is returned.
If the flight_no is not in the RAG index, a safe message is returned:
"已查询到订单对应航班为 MU001，但当前离线知识库没有该航班的餐食/行李资料。"

## Response Shape

When order-aware RAG succeeds:

```json
{
  "route": "offline_flight_rag",
  "workflow": "rag",
  "scenario": "order_aware_rag",
  "intent_level": "query_only",
  "resolved_order_id": "order_001",
  "policies_used": ["order_aware_offline_flight_rag"],
  "tools_executed": ["get_order_info", "get_flight_info"],
  "write_action_executed": false,
  "pending_action": null,
  "order_rag_gate_allowed": true,
  "order_rag_gate_reason": "order-aware rag allowed for order_id=order_001 knowledge_focus=meal",
  "order_rag_gate_order_id": "order_001",
  "order_rag_resolved_flight_no": "MU001",
  "rag_sources": [...]
}
```

## Safety Guarantees

- No business tools are executed beyond `get_order_info` and `get_flight_info` (both read-only)
- No `pending_action` is created or modified
- `write_action_executed` is always `false`
- Gate denies if session has a pending_action
- Gate denies if message contains write-action keywords
- Non-existent orders return business errors without calling RAG
- Flight numbers not in the RAG index return safe answers without hallucination

## Trace Steps

When order-aware RAG is evaluated:

- `_order_rag_gate_decision` — gate result with all 7 checks enumerated
- `_order_rag_resolve_order` — order resolution result (order_id, flight_id, status)
- `_order_rag_resolve_flight` — flight resolution result (flight_id, flight_no, status)
- `_offline_rag_answer` — RAG sources, chunks, validation (only if RAG called)

## MU001 in RAG Corpus

To enable order_001 → MU001 → RAG resolution, MU001 was added to the 20-record RAG corpus
(`data/rag_sources/flight_knowledge_20.json`) as the first entry. This means:

- `MU001 有餐食吗` → RAG (direct flight_no query, V1 gate)
- `order_001 有餐食吗` → resolve → MU001 → RAG (order-aware, V2 gate)
- `查一下 MU001` → business flight query (NOT RAG, the RAG gate's shadow-based V1 check prevents this)

## Eval

- 10 cases in `data/eval/v2_10/order_aware_rag_cases.json`
- Runner: `scripts/run_order_aware_rag_eval.py`
- Reports: `reports/v2_10/order_aware_rag_eval_report.json` / `.md`
- 5 allowed + 5 denied cases

## Limitations

- No pronoun-only references ("这趟航班", "我的航班")
- No dangerous write actions ("退票", "取消", "换座")
- No confirmations ("确认")
- No policy questions ("为什么退票要确认")
- No mixed multi-intent planning ("查 order_001 的航班，再告诉我 MU201 有没有餐食")
- No embedding/hybrid retrieval (keyword-only, same as V1)
