# EvoToolAgent

**Controlled Tool-use Agent Runtime for Airline Customer Service**

EvoToolAgent：面向航空客服业务的受控 Tool-use Agent 后端系统

A FastAPI-based airline customer-service Agent Runtime supporting multi-turn dialogue state management, safe tool execution, offline RAG, PostgreSQL, Redis session persistence, MCP integration, trace logging, and layered deterministic evaluation.

## What Problem It Solves

Real customer service agents need to query orders, calculate refunds, change seats, cancel orders, upgrade cabins, and answer flight knowledge questions. An LLM alone cannot safely execute database writes — it may misinterpret "退票能退多少钱" as a cancellation request, or treat "是的" after a RAG answer as confirmation of a pending seat change.

EvoToolAgent solves this through **pending confirmation**, **dialogue state tracking**, and **deterministic workflows**. Dangerous write actions never execute directly from raw user intent. Every state change passes through an explicit confirmation gate.

## Core Features

- General chat, order query, flight query
- Seat change with pending confirmation
- Refund inquiry (query-only, no pending)
- Refund/cancel with pending confirmation
- Cabin upgrade with pending confirmation
- Direct Flight RAG (flight_no + knowledge query)
- Order-aware RAG (order_id → flight_no → RAG)
- Dialogue State Manager (pending_action, dialogue_focus, pending_clarification, expired_pending_action)
- Trace logging (per-turn normalized_input, route, tools, pending lifecycle)
- PostgreSQL verified mode
- Redis session store with TTL
- MCP safe tool interface
- 10-suite deterministic eval framework

## Architecture

```
Frontend / MCP Client
  ↓
FastAPI /chat or MCP airline_chat
  ↓
Agent Runtime
  ├── Input normalization
  ├── Strong confirmation priority gate
  ├── Slot-filling (pending_clarification)
  ├── Dialogue State Manager
  ├── Intent Router / RAG Gate
  └── Workflow Dispatch
        ├── Business Tools (order, flight, seat, refund, upgrade)
        └── RAG Retriever (metadata_keyword / BM25)
              ↓
PostgreSQL / SQLite  +  Redis / Memory Session  +  Trace DB
              ↓
Eval Harness (10 suites, deterministic checks)
```

See [docs/architecture.md](docs/architecture.md) for Mermaid diagrams.

## Dialogue State Manager

| State | Purpose |
|---|---|
| `pending_action` | Dangerous operation waiting for confirmation. Has `created_user_turn` and `expires_after_user_turns`. |
| `pending_clarification` | Slot-filling when system needs missing info (e.g. order_id for refund). |
| `dialogue_focus` | What the assistant's last response was about: `pending_confirmation`, `non_pending_interruption`, `rag_answered`, `slot_filling`. |
| `expired_pending_action` | Recently expired pending, consumed by strong confirmation for explicit "已过期" response. |

### Confirmation Types

**Strong confirmation** (always executes valid pending):
确认 / 确认退票 / 确认换座 / 确认升舱 / 确认取消 / 执行吧

**Weak confirmation** (executes only when dialogue_focus == pending_confirmation):
是的 / 是 / 对 / 可以 / 好的 / 嗯

**Focus-matched action confirmation** (action words match pending workflow):
退票 (when refund focus), 换座 (when seat focus), 升舱 (when upgrade focus)

### Key Rules

- Strong confirmation runs at the very beginning of handle_message — before slot-filling, RAG, task gateway.
- Weak confirmation executes only when dialogue_focus.type == "pending_confirmation".
- After RAG/general_chat interruption, dialogue_focus changes to "non_pending_interruption" — weak confirmation is blocked.
- Dangerous writes NEVER execute directly. Always require pending confirmation.

## Safety Design

- `change_seat`, `cancel_order`, `execute_upgrade` require pending confirmation — never called directly from LLM output.
- Query-only refund ("退票能退多少钱") does not create a pending_action.
- Invalid order_id ("order_999") does not fallback to another order.
- RAG paths are read-only — never execute tools or modify DB.
- MCP does not expose dangerous write tools directly — they must go through `airline_chat`.
- Expired pending returns explicit "已过期" message.

## RAG Design

Two gated RAG integration modes:

| Mode | Trigger | Mechanism |
|---|---|---|
| Direct Flight RAG | User provides explicit flight_no | RAG gate checks safety conditions → query offline knowledge |
| Order-aware RAG | User provides order_id | Resolve order → flight_no → RAG gate → query with flight_no prefix |

200-record synthetic flight knowledge corpus. Two retriever backends: `metadata_keyword` (default) and `bm25` (local, no external deps).

## Infrastructure

| Component | Default | Optional |
|---|---|---|
| Database | SQLite | PostgreSQL (verified) |
| Session Store | Memory | Redis with TTL (verified) |
| MCP Server | stdio | — |

See `.env.postgres.example` and `.env.redis.example` for optional configurations.

## Eval Results

| Eval Suite | Result |
|---|---|
| Smoke Eval | **17/17** |
| Dialogue State Eval | **10/10** |
| Session Context Eval | **12/12** |
| Gated RAG Chat Eval | **12/12** |
| Order-aware RAG Eval | **10/10** |
| RAG Scale Eval | meta 29/30; bm25 29/30 |
| Redis Session Eval | **5/5** |
| MCP Tools Eval | **15/15** |
| Formal Eval V3.7 | **87/87** |
| Tau-style Eval V3.8 | tasks **20/20** pass^3; trials **60/60** |

```bash
python scripts/run_eval_suite_summary.py
```

## Quick Start

```bash
pip install -r requirements.txt
python scripts/seed_db.py --reset
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 for the chat UI.

## Eval Commands

**Core regression:**
```bash
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py
python scripts/run_dialogue_state_eval.py
python scripts/run_session_context_eval.py
```

**RAG:**
```bash
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_gated_rag_chat_eval.py
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_order_aware_rag_eval.py
python scripts/run_rag_scale_eval.py
```

**Expanded:**
```bash
python scripts/run_formal_eval.py
python scripts/run_tau_style_eval.py
```

**Infrastructure:**
```bash
python scripts/check_postgres_compat.py
USE_REDIS_SESSION=true python scripts/run_redis_session_eval.py
python scripts/run_mcp_tools_eval.py
python scripts/mcp_server.py
```

## Documentation

| Doc | Content |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Architecture diagrams (Mermaid) |
| [docs/final_project_summary.md](docs/final_project_summary.md) | Full project overview |
| [docs/eval_system_overview.md](docs/eval_system_overview.md) | Eval system architecture |
| [docs/interview_talk_track.md](docs/interview_talk_track.md) | Interview Q&A |
| [docs/resume_bullets.md](docs/resume_bullets.md) | Resume bullets (CN/EN) |
| [docs/final_demo_checklist.md](docs/final_demo_checklist.md) | Demo flows |
| [docs/known_limitations.md](docs/known_limitations.md) | Known limitations |
| [docs/mcp_integration.md](docs/mcp_integration.md) | MCP integration |
| [docs/demo_stable_v3_3.md](docs/demo_stable_v3_3.md) | Demo stable version |

## Known Limitations

- Not official tau-bench — tau-bench-style domain evaluation with rule-based simulation.
- RAG is offline/local synthetic data, not live web search.
- No auth/permission layer yet.
- Some colloquial expressions documented as future intent-expansion work.
- Qdrant shutdown warning from mem0 dependency does not affect results.

See [docs/known_limitations.md](docs/known_limitations.md) for full list.

## Technical Stack

| Layer | Technology |
|---|---|
| Framework | FastAPI + Uvicorn |
| LLM | DeepSeek API (OpenAI-compatible) |
| Database | SQLite (default) / PostgreSQL (verified) |
| Session | Memory (default) / Redis (verified) |
| ORM | SQLAlchemy 2.0 async |
| MCP | mcp >= 1.0.0 stdio server |
| RAG | metadata_keyword / BM25 retrievers |
| Eval | 10-suite deterministic harness |
