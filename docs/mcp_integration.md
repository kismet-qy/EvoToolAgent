# MCP Integration — EvoToolAgent

## What MCP Adds

MCP (Model Context Protocol) is an **external protocol layer**, not the Agent core. It lets external MCP clients (Claude Desktop, Cursor, etc.) interact with EvoToolAgent through a stdio JSON-RPC channel.

The Agent Runtime (`/chat`, dialogue state, pending confirmation, trace) remains unchanged. MCP is an additional entrypoint.

## Exposed Tools

| Tool | Type | Description |
|---|---|---|
| `airline_chat` | Controlled | Full Agent Runtime workflow with pending confirmation |
| `get_order_info` | Read-only | Query order by order_id |
| `get_flight_info` | Read-only | Query flight by flight_id or flight_no |
| `calculate_refund` | Read-only | Calculate refund amount, does NOT cancel |
| `search_flight_docs` | Read-only | Search offline flight knowledge (RAG) |

## Why Dangerous Write Tools Are NOT Exposed

`change_seat`, `cancel_order`, `execute_upgrade` are intentionally excluded from MCP. These tools modify database state and require:
- Pending confirmation (two-phase safety)
- Dialogue focus tracking
- Expiration handling
- Trace logging
- Post-write state verification

All of these are provided by the `airline_chat` entrypoint, which runs the full Agent Runtime workflow.

## How airline_chat Works

`airline_chat(session_id, message, user_id)` calls `AirlineCustomerServiceRuntime.handle_message()` with the given session_id. This reuses the entire `/chat` pipeline:

1. Input normalization
2. Strong confirmation priority gate
3. Slot-filling (pending_clarification)
4. Weak confirmation / focus-matched action confirmation
5. Task gateway + intent routing
6. Business workflow dispatch
7. Dialogue state update (pending_action, dialogue_focus)
8. Session persistence (memory or Redis)
9. Trace writing

The session_id is preserved exactly, enabling multi-turn MCP conversations that maintain pending_action, dialogue_focus, and session context across calls.

## Example Multi-Turn MCP Flows

### Seat Change
```
airline_chat(session_id="demo", message="帮我把 order_001 换到 14A")
→ returns confirmation prompt, pending_action exists

airline_chat(session_id="demo", message="确认")
→ executes change_seat, write_action_executed=true
```

### Refund Slot Filling
```
airline_chat(session_id="demo", message="退票")
→ asks for order_id

airline_chat(session_id="demo", message="order001")
→ creates cancel pending, shows refund amount

airline_chat(session_id="demo", message="确认")
→ executes cancel_order
```

### RAG Interruption
```
airline_chat(session_id="demo", message="帮我把 order_001 换到 14A")
→ seat pending created

airline_chat(session_id="demo", message="MU201 有餐食吗")
→ answers RAG question, pending preserved, focus changed

airline_chat(session_id="demo", message="是的")
→ does NOT execute (weak confirm after RAG interruption)
```

## How to Run

```bash
# Default SQLite + Memory session
python scripts/mcp_server.py

# With Redis session
USE_REDIS_SESSION=true REDIS_URL=redis://localhost:6379/0 python scripts/mcp_server.py

# With PostgreSQL
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/evotoolagent python scripts/mcp_server.py
```

## MCP Eval

```bash
python scripts/run_mcp_tools_eval.py
```

## Current Limitations

- Local stdio server only (no HTTP/SSE transport yet)
- No auth layer
- No remote MCP endpoint
- Direct write tools (change_seat, cancel_order, execute_upgrade) intentionally not exposed
- Requires DB seed before first use: `python scripts/seed_db.py --reset`
