# Release Checklist — V2.9 (Gated RAG V1)

## Pre-Release Verification

- [ ] `python -m compileall app/agent app/routing app/rag app/api app/schemas scripts` — passes
- [ ] `python scripts/run_gated_rag_chat_eval.py` — 12/12
- [ ] `python scripts/seed_db.py --reset && python scripts/run_smoke_eval.py` — 17/17
- [ ] `python scripts/run_rag_eval.py` — 56/56 (no regression)
- [ ] `python scripts/run_shadow_router_eval.py` — 15/15 shadow success, 0 timeouts
- [ ] Demo commands verified (see `docs/demo_commands.md`)
- [ ] `docs/` updated: architecture, capabilities, gated_rag_v1, demo, summary, release checklist
- [ ] `.env.example` updated with all config flags
- [ ] `README.md` updated with Gated RAG V1 + config documentation
- [ ] Git tag created: `v2.9-gated-rag-v1`

## Behavior Verification

- [ ] When `RAG_GATED_INTEGRATION_ENABLED=false`, `/chat` behavior is unchanged
- [ ] When enabled, `MU201 有餐食吗` → `route=offline_flight_rag`, `rag_gate_allowed=true`
- [ ] When enabled, `order_001 有餐食吗` → `rag_gate_allowed=false`
- [ ] When enabled, `帮我把 order_001 换到 14A` → pending_action created, `rag_gate_allowed=false`
- [ ] When enabled, `MU001 航班信息` → NOT intercepted by RAG (MU001 not in index)
- [ ] RAG path does not execute tools or create pending_action
- [ ] Trace contains `_shadow_router_decision`, `_rag_gate_decision`, `_offline_rag_answer` steps

## Release Notes

### New in V2.9

- **Gated RAG V1**: Offline flight knowledge RAG integrated into `/chat` with 12-condition safety gate
- **Fast Shadow Router**: Deterministic rule-based routing for all 15 eval cases (0 LLM timeouts, 0.3ms avg latency)
- **Router Shadow Mode fix**: Fixed config/read-path inconsistency where shadow showed "disabled" despite being enabled
- **Safety mismatch compatibility**: `action_prepare` and `pending_action` routes correctly recognized as compatible with shadow `business_tool` predictions
- **RAG gate index check**: Flight_no must exist in RAG index before gate allows (prevents intercepting business flight queries)

### Known Limitations
- Order-aware RAG (order_id → flight_no → RAG) not yet implemented
- Pronoun/context RAG not yet implemented
- Policy RAG not yet integrated into /chat
- Vector/semantic search not yet implemented
