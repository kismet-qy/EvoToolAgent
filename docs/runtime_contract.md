# EvoToolAgent Runtime Contract V2.0.4

## Architecture principle

- **Semantic memory (Mem0)** is advisory only.
- **Short-term deterministic session state** stores current process state.
- **DB/tools** are source of truth.
- **pending_action and guardrails** authorize sensitive writes.
- **LLM** generates language from runtime state; it must not create or imply state changes.

## Module responsibility boundaries

### 1. InputNormalizer (`app/agent/input_normalizer.py`)

**Responsibilities:**
- Normalize raw user text (trim, clean).
- Extract structured signals: `detected_domain`, `action_type`, `intent_level_hint`.
- Detect pure confirmation strictly (`is_pure_confirmation`, `confirmation_reason`).
- Detect fee inquiry, policy question, status query, explicit execute request, preference request.
- Normalize order IDs: `order001 / Order001 / ORDER001 / order 001 / order-001 → order_001`.
- Extract target seat (e.g., `11A`).
- Parse seat preferences (window, aisle, avoid middle, exit row).
- Detect followup and implicit references.
- Detect capability requirements (upgrade_quote, rebooking).

**Must NOT:**
- Call tools.
- Decide final route.
- Create `pending_action`.
- Generate user-facing answer.

**Pure confirmation rules:**
- Short message (≤12 中文字符 or ≤20 total chars).
- Contains confirmation keywords (`确认`, `好的`, `就这个`, `换吧` etc.).
- Does NOT contain business query words (`我的票`, `订单`, `多少钱`, `从哪到哪` etc.).
- Single-char confirms (`可以`, `对`, `是`) only count if `pending_action` exists.

### 2. IntentRouter (`app/agent/intent_router.py`)

**Responsibilities:**
- Decide route from `normalized` input + deterministic session state + verified references.
- Follow fixed routing priority (see below).

**Must NOT:**
- Call tools.
- Generate user-facing answer.
- Create `pending_action`.
- Execute writes.

**Routing priority (fixed order):**

| Priority | Condition | Route | intent_level | Write |
|----------|-----------|-------|-------------|-------|
| 0a | pure confirm + valid pending | `pending_action` | `execute` | Allowed with guard |
| 0b | pure confirm + no pending | `clarification` | `query_only` | Forbidden |
| 1 | booking/rebooking | `unsupported` | `query_only` | Forbidden |
| 2 | fee/policy inquiry | `knowledge_policy` / `policy_tool_answer` | `query_only` | Forbidden |
| 3 | status query | `simple_rule` | `query_only` | Forbidden |
| 4 | explicit sensitive request | `action_prepare` | `need_confirmation` | Forbidden |
| 5 | preference/possibility | `policy_tool_answer` / `scenario_agent` | `need_confirmation` | Forbidden |
| 6 | complex multi-goal | `scenario_agent` | per normalized | Forbidden |
| 7a | unsupported capability | `unsupported_with_context` | `query_only` | Forbidden |
| 7b | unresolvable | `clarification` | `query_only` | Forbidden |

### 3. OrderResolver (`app/agent/order_resolver.py`)

**Resolution priority:**
1. `normalized_order_id` from current message
2. `explicit_order_id` from current message
3. Session scratchpad `last_order_id`
4. Mem0 `recent_order_id` (DB verified)
5. Exactly one active/upcoming order for user_id
6. Multiple candidates → clarification with summaries
7. Unresolved → clarification

**Must NOT:** Generate final answer. Execute writes.

### 4. Mem0 adapter (`app/memory/mem0_adapter.py`)

**Responsibilities:**
- Store and retrieve semantic memories.
- Provide advisory context only.

**Must NOT:** Authorize `change_seat`/`cancel_order`. Override DB/tool results.

### 5. Runtime / StateMachine (`app/agent/airline_runtime.py`)

**Owns:** Session scratchpad, `inquiry_context`, `action_proposal`, `pending_action`, tool execution, cache invalidation, post-write verification.

**Canonical session scratchpad fields:**
```
last_order_id, last_flight_id, last_flight_no, last_origin, last_destination,
last_workflow, last_topic, last_route, last_action_type,
last_seat_options_summary, last_recommended_seat, last_refund_summary,
inquiry_context, action_proposal, pending_action,
last_tools_executed, last_tools_blocked, last_grounded_state_summary
```

**Confirmation state machine:**
```
none → [fee/policy query] → inquiry_context
     → [recommendation]   → action_proposal (no write)
     → [explicit request]  → pending_action (waiting_confirmation)
     → [user confirms]     → execute → verified → clear

pending_action → [user confirms + verify] → execute → clear
               → [expired] → clear → clarification
               → [seat mismatch] → clear → clarification
```

**State rules:**
- If `resolved_order_id` exists, `scratchpad.last_order_id` must be written before final debug response.
- Debug must be built from updated scratchpad, not pre-request snapshot.
- `answer` uses current order context → `scratchpad.last_order_id` visible in debug.

### 6. Tool Executor (`app/agent/executor.py`)

**Responsibilities:**
- Execute tools through `TOOL_REGISTRY`.
- For sensitive tools, respect `intent_level` and PolicyChecker.
- Return structured `ExecutionResult`.

**Must NOT:** Expose raw JSON parsing errors directly to user.

### 7. Response Generator (in `airline_runtime.py`)

**Invariants:**
1. Cannot claim successful writes unless `tools_executed` and `post_write_verification` prove success.
2. Cannot ask executable confirmation unless `pending_action` exists.
3. Cannot invent fees when quote tool is missing.
4. Fee inquiry must not create or execute `pending_action`.
5. Normal business query must never return no-pending-action template.
6. `route=scenario_agent` may never execute sensitive write tools directly.

## Grounded response guard

Before returning answer:
- If answer contains `请确认是否要|是否确认|确认换到|将座位从.*更换|确认取消` → `pending_action` must exist.
- If answer says action succeeded → `tools_executed` must contain the tool AND `write_action_executed=true`.
- If consistency check fails → rewrite answer using safe template.

## Post-write verification

After `change_seat`:
1. Re-query DB order info.
2. Verify `current_seat == target_seat`.
3. Only if verified → mark success, clear caches.
4. If failed → mark blocked, keep pending, do not claim success.

After `cancel_order`:
1. Re-query order status.
2. Verify status changed.

## Safe error handling

If LLM JSON parsing or tool execution fails:
- User-facing answer: "抱歉，我刚才处理请求时遇到问题，当前没有执行任何变更。您可以重新说明要查询或办理的内容。"
- Debug includes: `parse_error_type`, `parse_error_summary`, `safe_error_response_applied`.
- Never expose raw parse errors to user.
