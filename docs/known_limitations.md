# Known Limitations — EvoToolAgent v3.8

## Evaluation

- **Not official tau-bench**: Tau-style Eval is tau-bench-inspired domain evaluation with rule-based user simulation. Not connected to the tau-bench leaderboard or standard benchmark infrastructure.
- **No LLM user simulator**: Tau-style Eval uses deterministic rule-based simulation. An LLM-based user simulator would increase coverage of colloquial and ambiguous expressions.
- **RAG Scale Eval**: One case ("MU201 的航班还有哪些") has ambiguous expectation — the query explicitly contains MU201, so returning MU201 is correct retrieval behavior. The expected `not_found` label should be reclassified.

## Airline Domain

- **Simplified policies**: Refund amounts and upgrade prices use hardcoded rules. Not based on real airline fare rules.
- **Colloquial expressions**: Phrases like "不坐了帮我退掉", "不想要了", "改到" (instead of "换到") are not fully covered. Documented as future intent-expansion work.
- **Synthetic data**: 8 seed orders, 1 flight. Not representative of production diversity.
- **RAG corpus**: 200 synthetic flight records (PDF/MD/JSON). Not live or real flight data.

## Infrastructure

- **No auth layer**: No authentication, authorization, or user isolation beyond session_id.
- **No rate limiting**: No request throttling or abuse prevention.
- **No production hardening**: No logging aggregation, monitoring, alerting, or CI/CD pipeline.
- **Docker not final scope**: Docker Compose config exists but is not verified in the current environment.

## Runtime

- **LLM dependency**: Answer generation uses LLM via DeepSeek API. Answer quality depends on model behavior and temperature.
- **No streaming**: All responses are synchronous (no SSE/streaming support).
- **Single-process**: No horizontal scaling or load balancing design.

## MCP

- **Local stdio only**: No remote HTTP/SSE MCP transport.
- **No auth on MCP channel**: MCP clients are trusted (local process boundary).
- **Dangerous write tools not exposed**: This is intentional safety design, not a limitation.

## Non-Issues

- **Qdrant shutdown warning**: `sys.meta_path is None` during Python shutdown. Comes from the mem0 dependency's Qdrant client. Does not affect eval results or runtime behavior.
- **Windows console encoding**: Some Chinese characters may appear garbled in terminal output. This is a Windows terminal limitation, not a system bug.
