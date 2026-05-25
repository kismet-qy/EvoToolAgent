# EvoToolAgent Architecture

> Version: V2.9 (Gated RAG V1)
> Updated: 2026-05-25

---

## Overview

EvoToolAgent is an observable and evaluable airline customer-service Tool-use Agent Runtime.
It combines business tools, pending-confirmation safety, offline RAG, shadow routing,
and a trace system into a single FastAPI application.

## High-Level Architecture

```
POST /chat
  |
  ├── Session Load (memory / Redis)
  ├── Mem0 Memory Context (optional)
  ├── Input Normalizer
  ├── Shadow Router (observational, fast-rule → LLM → regex fallback)
  ├── RAG Gate (V1: explicit flight_no knowledge queries only)
  │     ├── Allowed → Offline RAG → answer
  │     └── Denied  → continue below
  ├── Task Gateway (decide_turn)
  ├── Intent Router
  ├── Order Resolver
  ├── Scenario Planner + Policy Retriever
  ├── Pending Manager
  ├── Tool Executor (order / flight / seat / refund / upgrade / user)
  ├── Response Postprocessor
  ├── Session Save
  └── Trace Writer (independent DB session)
       │
       ├── _normalized_input
       ├── _route_decision
       ├── tools_executed / tools_blocked
       ├── _pending_action
       ├── _write_action
       ├── _shadow_router_decision
       ├── _rag_gate_decision
       ├── _offline_rag_answer
       ├── _latency_ms
       └── final_answer
```

## Component Map

| Component | Module | Role |
|-----------|--------|------|
| Input Normalizer | `app/agent/input_normalizer.py` | Extract domain, action_type, entities from user message |
| Shadow Router | `app/routing/fast_shadow_router.py` + `app/routing/llm_router.py` | Classify message route observationally (fast-rule → LLM → regex) |
| RAG Gate | `app/routing/rag_gate.py` | 12-condition safety gate for Gated RAG V1 |
| Task Gateway | `app/agent/task_gateway.py` | High-level turn classification (general_chat / pending / seat_selection / business) |
| Intent Router | `app/agent/intent_router.py` | Detailed route classification and tool permissions |
| Order Resolver | `app/agent/order_resolver.py` | Resolve order references (explicit order_id vs session context) |
| Scenario Planner | `app/agent/scenario_planner.py` | Plan subgoals and tool sequences for business scenarios |
| Policy Retriever | `app/knowledge/policy_retriever.py` | Retrieve policy rules for grounding |
| Pending Manager | `app/agent/pending_manager.py` | Manage pending_action lifecycle (create / expire / clear) |
| Tool Executor | `app/agent/executor.py` | Execute registered business tools |
| Response Postprocessor | `app/agent/response_postprocessor.py` | Format final response |
| Offline RAG | `app/rag/flight_retriever.py` + `app/rag/answer_builder.py` | Keyword search + focused answer generation |
| Trace Writer | `app/agent/trace.py` + `app/agent/airline_runtime.py` | Persist trace steps to DB |
| Session Store | `app/session/` | Memory or Redis-backed session storage |

## Configuration Flags

| Flag | Default | Purpose |
|------|---------|---------|
| `ROUTER_SHADOW_ENABLED` | `false` | Enable Shadow Router (observational only) |
| `ROUTER_SHADOW_TIMEOUT_MS` | `1500` | Shadow Router LLM timeout in ms |
| `RAG_GATED_INTEGRATION_ENABLED` | `false` | Enable Gated RAG V1 in /chat |
| `MAX_AGENT_STEPS` | `5` | Max LLM agent steps per turn |
| `USE_REDIS_SESSION` | `false` | Use Redis for sessions (requires Redis) |

All safety flags default to `false`. For local demo, set all three Shadow/RAG flags to `true`.

## Safety Layers

1. **Pending-Confirmation**: State-changing operations require user confirmation before execution
2. **RAG Gate (V1)**: 12 conditions block RAG from handling orders, writes, pronouns, and confirmations
3. **Shadow Router**: Observational only — never affects real routing
4. **Trace System**: Independent DB session — trace failures never affect /chat
5. **Read-Only Classification**: `READ_ONLY_ROUTES` and `STATE_CHANGING_TOOLS` enforce tool permissions

## RAG Module (Standalone + Gated)

The offline RAG module serves two paths:

1. **`POST /rag/query`** — standalone API, always available
2. **`POST /chat`** — gated integration (V1), only when `RAG_GATED_INTEGRATION_ENABLED=true` and all 12 gate conditions pass

The RAG module uses keyword/BM25-style retrieval (no vector DB) over 20 flight records.
See `docs/gated_rag_v1.md` for full gating rules.

## Router Shadow Mode

The Shadow Router pipeline (`route_message_dry_run`):

```
1. fast_route_message() → "fast_rule" backend (sync, ~0.3ms)
2. LLM routing → "llm" backend (async, ~200-1500ms)
3. Regex fallback → "regex_fallback" backend (sync)
```

Shadow Router runs alongside every /chat request when `ROUTER_SHADOW_ENABLED=true`.
It never affects real routing, tool execution, or the final answer.
