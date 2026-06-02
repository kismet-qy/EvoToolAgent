# EvoToolAgent

**Controlled Tool-use Agent Runtime for Airline Customer Service**

A self-built airline customer service Agent that safely executes irreversible tools (refund/cancel, seat change, upgrade) through a multi-layer confirmation gating mechanism. Built with FastAPI + SQLAlchemy + DeepSeek API.

The core problem this project solves: LLMs cannot safely execute database write operations directly — "how much can I get if I refund" could be misinterpreted as a cancellation request. EvoToolAgent prevents this through **pending confirmation gating**, **dialogue state tracking**, and **deterministic workflows**.

## Key Features

- **Controlled Tool-Use Agent Runtime**: Rule-based routing + LLM Agent Loop hybrid architecture
- **Two-Stage Dangerous Action Execution**: All writes go through prepare → confirm → execute
- **Three-Level Confirmation Mechanism**: Strong confirmation, weak confirmation (dialogue-focus-gated), and focus-matched action confirmation
- **RAG with Safety Gating**: Offline flight knowledge retrieval (metadata_keyword / BM25) with 12 safety checks; order-aware RAG resolves order → flight_no → knowledge
- **Dialogue State Manager**: pending_action, dialogue_focus, pending_clarification, expired_pending_action — single source of truth
- **Multi-User Order Isolation**: user-aware order resolution, composite session keys, cross-user access denied
- **PostgreSQL + SQLite**: SQLite default, PostgreSQL verified via `asyncpg`
- **Redis Session Store**: Optional Redis-backed session state with TTL
- **MCP Safe Tool Interface**: stdio MCP server, dangerous write tools not directly exposed
- **SSE Agent Event Streaming**: `/chat/stream` streams routing, pending, tools, final events
- **Trace Pipeline**: Complete per-turn trace logging (normalized input, route decision, tool execution, pending lifecycle, write verification)
- **10-Layer Deterministic Eval Harness**: 200+ test cases across 11 eval suites

## Architecture

```
Frontend / MCP Client
     │
     ▼
FastAPI /chat  or  MCP airline_chat
     │
     ▼
Agent Runtime
  ├── Input Normalization (keyword + regex)
  ├── Strong Confirmation Priority Gate
  ├── Slot Filling (pending_clarification)
  ├── Dialogue State Manager
  ├── Intent Router / Task Gateway / RAG Gate
  └── Workflow Dispatcher
        ├── Business Tools (order, flight, seat, refund, upgrade)
        └── RAG Retriever (metadata_keyword / BM25)
              │
              ▼
PostgreSQL / SQLite  +  Redis / Memory Session  +  Trace DB
              │
              ▼
Eval Harness (11 suites, deterministic checks)
```

See [docs/architecture.md](docs/architecture.md) for full diagram.

## Quick Start

```bash
# Setup
python -m venv .venv
source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env         # edit .env with your API key

# Seed and run
python scripts/seed_db.py --reset
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000 for the chat interface.

## API Example

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "user_001",
    "session_id": "demo",
    "message": "帮我把 order_001 换到 14A"
  }'
```

Response includes `answer`, `route`, `pending_action`, `tools_executed`, `write_action_executed`, `trace_id`, and diagnostics.

SSE streaming:

```bash
curl -N -X POST http://127.0.0.1:8000/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo","message":"帮我把 order_001 换到 14A"}'
```

## Run Evals

```bash
# Quick summary (reads existing reports)
python scripts/run_eval_suite_summary.py

# Core regression
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py
python scripts/run_dialogue_state_eval.py
python scripts/run_session_context_eval.py

# RAG
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_gated_rag_chat_eval.py
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_order_aware_rag_eval.py
python scripts/run_rag_scale_eval.py

# Extended
python scripts/run_formal_eval.py
python scripts/run_tau_style_eval.py
python scripts/run_multi_user_eval.py
```

## Eval Results

| Eval Suite | Result |
|---|---|
| Smoke Eval | 17/17 |
| Dialogue State Eval | 10/10 |
| Session Context Eval | 12/12 |
| Gated RAG Eval | 12/12 |
| Order-aware RAG Eval | 10/10 |
| RAG Scale Eval | metadata_keyword 29/30; bm25 29/30 |
| Redis Session Eval | 5/5 |
| MCP Tools Eval | 15/15 |
| Multi-user Eval | 8/8 |
| Formal Eval | 87/87 |
| Tau-style Eval | 20/20 pass^3; 60/60 trials |

See [docs/eval_results.md](docs/eval_results.md) for reproduction commands.

## Project Structure

```
app/
├── agent/          Agent Runtime (30+ modules)
├── api/            FastAPI routes (chat, tools, traces, rag, routing, health)
├── core/           Config + LLM client
├── tools/          Business tools (user, flight, order, refund, seat, upgrade)
├── storage/        SQLAlchemy models + seed data
├── session/        Memory/Redis session store
├── rag/            Offline RAG (retriever, answer builder, chunker)
├── routing/        LLM Router, RAG gate, shadow router
├── eval/           Eval harness (runner, scorer, trace checker, state verifier)
├── schemas/        Pydantic request/response models
├── knowledge/      Policy retriever
├── memory/         Mem0 adapter
└── static/         Frontend chat UI
data/
├── eval/           Eval case definitions (JSON)
├── eval_tasks/     Task definitions
├── policies/       Policy documents (Markdown)
├── rag_index/      RAG indexes (JSON)
└── rag_sources/    RAG source documents (JSON/MD/PDF)
scripts/            Eval + utility scripts
docs/               Documentation
tests/              Unit tests (pytest)
```

## Documentation

| Document | Content |
|----------|---------|
| [docs/architecture.md](docs/architecture.md) | Architecture diagram |
| [docs/eval_results.md](docs/eval_results.md) | Full eval results and reproduction |
| [docs/multi_user_isolation.md](docs/multi_user_isolation.md) | Multi-user isolation design |
| [docs/mcp_usage.md](docs/mcp_usage.md) | MCP integration |
| [docs/known_limitations.md](docs/known_limitations.md) | Known limitations |

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Framework | FastAPI + Uvicorn |
| LLM | DeepSeek API (OpenAI-compatible) |
| Database | SQLite (default) / PostgreSQL (verified) |
| Session | Memory (default) / Redis (verified) |
| ORM | SQLAlchemy 2.0 async |
| MCP | mcp >= 1.0.0 stdio server |
| RAG | metadata_keyword / BM25 retriever |
| Eval | 11-suite deterministic harness |

## Known Limitations

See [docs/known_limitations.md](docs/known_limitations.md). Key points:

- `user_id` is demo-level trusted input — no JWT/OAuth/login.
- SSE streaming is Agent event-level, not token-level LLM streaming.
- Tau-style Eval is self-built tau-bench-style domain eval, not official tau-bench leaderboard.
- No high-concurrency stress testing.
- Skill Registry / EvalTriage are auxiliary zero-runtime modules.

## License

MIT
