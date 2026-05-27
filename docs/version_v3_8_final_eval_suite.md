# Version v3.8-final-eval-suite

**Date**: 2026-05-27

## Stable Capabilities

- Full /chat Agent Runtime with 6 business tools
- Dialogue State Manager (pending_action, dialogue_focus, pending_clarification, expired_pending_action)
- Strong/weak/focus-matched confirmation safety
- Offline Flight RAG (direct + order-aware)
- PostgreSQL verification mode
- Redis session store with TTL
- MCP stdio server (5 tools, safe boundary)
- Per-turn trace logging
- 10-suite deterministic eval framework

## Final Eval Results

| Suite | Result |
|---|---|
| Smoke Eval | 17/17 |
| Dialogue State Eval | 10/10 |
| Session Context Eval | 12/12 |
| Gated RAG Chat Eval | 12/12 |
| Order-aware RAG Eval | 10/10 |
| RAG Scale Eval | meta 29/30; bm25 29/30 |
| Redis Session Eval | 5/5 |
| MCP Tools Eval | 15/15 |
| Formal Eval V3.7 | 87/87 |
| Tau-style Eval V3.8 | tasks 20/20 pass^3; trials 60/60 |

## Quick Start

```bash
pip install -r requirements.txt
python scripts/seed_db.py --reset
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Eval Commands

```bash
python scripts/run_eval_suite_summary.py
python scripts/run_smoke_eval.py
python scripts/run_dialogue_state_eval.py
python scripts/run_session_context_eval.py
python scripts/run_formal_eval.py
python scripts/run_tau_style_eval.py
```

## Known Notes

- RAG Scale has one ambiguous case (expectation issue, not retriever bug)
- Tau-style eval is tau-bench-inspired, not official tau-bench
- Some colloquial expressions documented as future intent-expansion work
- Qdrant shutdown warning does not affect results

## Next Possible Phases

- Intent paraphrase expansion (colloquial refund/seat/upgrade phrases)
- LLM-based user simulator for Tau-style eval
- Official tau-bench adapter
- Remote MCP HTTP/SSE transport
- Docker production profile full verification
- Auth/permission layer
