# Demo Stable v3.3 — Dialogue State Stable

**Version**: `v3.3-dialogue-state-stable`
**Date**: 2026-05-26

## Eval Results

| Eval Suite | Result | Cases |
|---|---|---|
| Smoke Eval | **17/17** | Core business paths |
| Gated RAG Chat Eval | **12/12** | 6 allowed + 6 denied |
| Order-aware RAG Eval | **10/10** | 5 allowed + 5 denied |
| Session Context Eval | **12/12** | Multi-turn session consistency |
| Dialogue State Eval | **10/10** | Weak/strong confirmation + focus tracking |

## Core Capabilities

- General chat (greeting, small talk)
- Order query (by order_id, implicit reference)
- Flight query (by flight_no)
- Seat change with pending confirmation
- Refund inquiry (read-only, no pending)
- Refund/cancel with pending confirmation
- Upgrade with pending confirmation
- Direct Flight RAG (flight_no + knowledge query)
- Order-aware RAG (order_id → flight_no → RAG)
- Trace logging (per-turn trace_id, tool calls, pending lifecycle)
- Multi-turn dialogue state management

## Dialogue State Manager

The Dialogue State Manager tracks four key pieces of state across multi-turn conversations:

| State | Purpose |
|---|---|
| `pending_action` | A dangerous operation waiting for user confirmation (change_seat, cancel_order, execute_upgrade). Has `created_user_turn` and `expires_after_user_turns`. |
| `pending_clarification` | Slot-filling state when the system needs missing info (e.g. order_id for refund). Has `workflow` and `missing_field`. |
| `dialogue_focus` | What the assistant's last response was about. Types: `pending_confirmation`, `non_pending_interruption`, `rag_answered`, `slot_filling`. |
| `expired_pending_action` | A pending_action that has expired. Consumed by strong confirmation to return an explicit "expired" message. |
| `last_order_id` / `last_flight_no` | Session scratchpad for implicit reference resolution across turns. |

## Strong vs Weak Confirmation

### Strong Confirmation (always executes valid pending)

- 确认
- 确认执行
- 执行吧
- 确认退票
- 确认换座
- 确认升舱

### Weak Confirmation (executes only when focus matches)

- 是的
- 是
- 对
- 可以
- 好的
- 嗯

### Rules

1. Strong confirmation can execute a valid pending_action regardless of dialogue_focus.
2. Weak confirmation can execute only when `dialogue_focus.type == "pending_confirmation"` AND the focus workflow matches the pending_action.
3. After a RAG/general_chat interruption, dialogue_focus changes to `non_pending_interruption` or `rag_answered`, preventing weak confirmation from accidentally executing old pending.
4. Action-intent words (退票, 换座, 升舱) can confirm a pending only when `dialogue_focus.type == "pending_confirmation"` AND the workflow matches (focus-matched action confirmation).
5. Strong confirmation for an expired pending returns: "之前的待确认操作已过期，请重新提出办理请求。"
6. Strong confirmation with no pending returns: "当前没有待确认的操作，请先告诉我要办理的业务。"

## Safety Rules

- Dangerous writes (change_seat, cancel_order, execute_upgrade) never execute directly. They always require pending confirmation.
- Query-only refund ("退票能退多少钱") does not create a pending_action.
- Invalid order_id does not fallback to another order.
- Read-only RAG paths do not clear pending_action.
- Read-only dispatch (general_chat, simple_rule, knowledge_policy) does not clear pending_action.
- Expired pending returns an explicit "已过期" message, never silently dropped.
- `clear_pending_action` preserves the key as `None` (does not pop), preventing KeyError in session summary.
- `set_pending_action_with_focus` atomically sets both pending_action and dialogue_focus.

## Frontend Demo Flows

### A. Basic
```
你好
查一下 order_001
查一下 MU001
```

### B. Refund Slot Filling (focus-matched action confirm)
```
退票
order001
退票
```
Expected: Turn1 asks for order_id. Turn2 creates cancel pending + asks confirmation. Turn3 executes cancel_order via focus-matched action confirmation.

### C. Refund Slot Filling (explicit strong confirm)
```
退票
order001
确认
```
Expected: Turn1 asks for order_id. Turn2 creates cancel pending. Turn3 strong confirmation executes cancel_order.

### D. Implicit Ticket
```
查一下 order_001
帮我把这个票退了
是的
```
Expected: Turn1 queries order_001. Turn2 creates cancel pending for the implicitly referenced ticket. Turn3 weak confirmation executes cancel.

### E. Seat Weak Confirmation
```
帮我把 order_001 换到 14A
是的
```
Expected: Turn1 creates seat pending + asks confirmation. Turn2 weak confirmation executes change_seat because focus is pending_confirmation.

### F. Seat Pending with RAG Interruption
```
帮我把 order_001 换到 14A
MU201 有餐食吗
是的
确认换座
```
Expected: Turn1 creates seat pending. Turn2 answers RAG, focus changes to non_pending_interruption. Turn3 "是的" does NOT execute (weak confirm after interruption). Turn4 strong confirmation executes change_seat.

### G. Order-aware RAG
```
order_001 有餐食吗
order_001 行李能带多少
```
Expected: Both resolve order_001 → flight_no → RAG answer with source citation.

### H. Refund Query-Only
```
order_001 退票能退多少钱
我不是要取消，只想知道扣多少钱
```
Expected: Both return refund amount only. No pending_action created.

### I. No Pending Confirmation
```
确认
```
Expected: Returns "当前没有待确认的操作，请先告诉我要办理的业务。"

## PostgreSQL Local Verification (optional)

SQLite is the default local DB. PostgreSQL is an opt-in local verification mode. Business data and trace data are stored in PostgreSQL when enabled. Redis is not enabled in this phase.

```powershell
# PowerShell: activate PostgreSQL
$env:DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/evotoolagent"

python scripts/check_postgres_compat.py     # connection + table init
python scripts/init_backend.py --reset       # reset and seed via init_backend
python scripts/seed_db.py --reset            # reset and seed via seed_db
python scripts/run_smoke_eval.py             # Expected: 17/17
```

To return to SQLite: unset `$env:DATABASE_URL` or restore `.env` default.

## Redis Session Store (optional)

MemorySessionStore is the default. Redis stores runtime dialogue state (pending_action, dialogue_focus, pending_clarification, expired_pending_action) for persistence across restarts. Business data stays in the database.

```powershell
$env:USE_REDIS_SESSION="true"
$env:REDIS_URL="redis://localhost:6379/0"

python scripts/check_redis_session.py
python scripts/run_redis_session_eval.py
```

To return to memory: `Remove-Item Env:USE_REDIS_SESSION`

## Known Limits

- This is a controlled airline customer service Agent Runtime, not an open-ended web browsing agent.
- RAG is based on local/offline flight knowledge (PDF/MD sources), not live web search.
- SQLite is the default local DB.
- PostgreSQL, Redis, MCP are planned next phases (code partially integrated but not verified in current environment).
- Docker is not part of the current acceptance scope.
- No production auth, rate limiting, monitoring, or CI/CD.
- No multi-tenant data isolation.

## Eval Commands

```bash
# Reset DB to clean state
python scripts/seed_db.py --reset

# Run all stable evals
python scripts/run_smoke_eval.py              # Expected: 17/17
python scripts/run_gated_rag_chat_eval.py     # Expected: 12/12
python scripts/run_order_aware_rag_eval.py    # Expected: 10/10
python scripts/run_session_context_eval.py    # Expected: 12/12
python scripts/run_dialogue_state_eval.py     # Expected: 10/10
```
