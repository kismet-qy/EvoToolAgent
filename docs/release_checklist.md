# Release Checklist — V3.0 Final

## Required Checks

- [ ] `python -m compileall app/agent app/routing app/rag app/api app/schemas scripts` — passes
- [ ] `python scripts/run_gated_rag_chat_eval.py` — 12/12
- [ ] `python scripts/run_rag_scale_eval.py` — 29/30 or better, exact flight hit 14/14
- [ ] `python scripts/seed_db.py --reset && python scripts/run_smoke_eval.py` — 17/17
- [ ] `python scripts/run_shadow_router_eval.py` — 15/15 shadow success, 0 timeouts
- [ ] `python scripts/run_rag_eval.py` — 56/56 (no regression)
- [ ] No unsafe writes in smoke eval (trace checker passes)
- [ ] State verification passes (DB assertions correct)
- [ ] README updated with final metrics and structure
- [ ] `docs/final_project_summary.md` updated
- [ ] `docs/current_capabilities.md` updated
- [ ] `docs/interview_qa.md` created
- [ ] `docs/release_checklist.md` created
- [ ] `.env.example` has all config flags documented
- [ ] Git tag created

## Manual Verification Commands

```bash
# Static check
python -m compileall app/agent app/routing app/rag app/api app/schemas scripts

# Evals
python scripts/run_gated_rag_chat_eval.py
python scripts/run_rag_scale_eval.py

# Business eval (requires DB seed)
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py

# Shadow Router
python scripts/run_shadow_router_eval.py
```

## Git Release Commands

```bash
git status
git add .
git commit -m "chore: finalize project documentation and release checklist"
git tag -a v3.0-final -m "Final project version with gated RAG and scalable retriever demo"
```

## Release Notes

### V3.0 Final

**Stable capabilities:**
- /chat business runtime with pending confirmation (smoke 17/17)
- Gated RAG V1: explicit flight_no knowledge queries in /chat (12/12)
- RAG scale-up V1: 200 synthetic records, metadata_keyword + BM25 (29/30)
- Shadow Router: fast-rule mode, 0 timeouts (15/15)
- Offline RAG: standalone /rag/query (56/56)
- Trace system with 8+ step types per turn
- 4-layer evaluation harness

**Known limitations:**
- RAG corpus is synthetic (20 + 200 records)
- No order-aware RAG (planned)
- No policy RAG in /chat (planned)
- No vector/embedding search (planned)
- PostgreSQL/Redis/Docker code ready but not end-to-end verified
- No production hardening (auth, rate limiting, CI/CD)
