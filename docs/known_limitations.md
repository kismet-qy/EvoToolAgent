# Known Limitations — EvoToolAgent v4.4

## Evaluation

- **Not official tau-bench**: Tau-style Eval is a self-built tau-bench-style domain eval with rule-based user simulation. It is not connected to the official tau-bench leaderboard or benchmark infrastructure.
- **No LLM-based user simulator**: Tau-style Eval uses deterministic rule-based simulation. An LLM-based user simulator would increase coverage of colloquial and ambiguous expressions.
- **RAG Scale Eval**: One case expects `not_found` for a query that explicitly contains the flight number — correct retrieval behavior, expectation should be reclassified.

## Airline Domain

- **Simplified policies**: Refund amounts and upgrade prices use hardcoded rules, not real airline fare rules.
- **Colloquial expressions**: Some colloquial phrases are not yet covered. Recorded for future intent extension work.
- **Synthetic data**: 10 seed orders, 1 flight. Not representative of production diversity.
- **RAG corpus**: 200 synthetic flight records (PDF/MD/JSON). Not real-time flight data.

## Infrastructure

- **No authentication layer**: `user_id` is demo-level trusted input. No JWT/OAuth/login. User-aware order isolation exists at the application layer, but identity is not cryptographically verified.
- **No rate limiting**: No request throttling or abuse prevention.
- **No production hardening**: No log aggregation, monitoring, alerting, or CI/CD pipeline.
- **Docker not fully verified**: Docker Compose config is in place but not validated in current environment.

## Runtime

- **LLM dependency**: Answer generation uses LLM (DeepSeek API). Answer quality depends on model behavior and temperature.
- **SSE is Agent event streaming**: `/chat/stream` streams Agent runtime events (routing, pending, tools, final), not token-level LLM streaming.
- **Single process**: No horizontal scaling or load balancing design.
- **No high-concurrency stress testing**.

## MCP

- **Local stdio only**: No remote HTTP/SSE MCP transport.
- **No auth on MCP channel**: MCP clients are trusted (process boundary isolation).
- **Dangerous write tools not exposed**: This is an intentional safety design, not a limitation.

## Skill Registry / EvalTriage

- Auxiliary zero-runtime metadata layer. Not used in the main /chat execution path.

## Non-issues

- **Qdrant shutdown warning**: `sys.meta_path is None` on Python exit. Comes from mem0 dependency's Qdrant client. Does not affect eval results or runtime behavior.
- **Windows console encoding**: Some Chinese characters may appear garbled in terminal output. This is a Windows terminal limitation, not a system bug.
