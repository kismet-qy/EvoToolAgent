# Redis Session Eval V3.5 Report

**Generated**: 2026-05-26T15:07:19.982295+00:00

**Redis backend**: redis://localhost:6379/0

## Summary

| Total | Passed | Failed |
|---|---|---|
| 5 | 5 | 0 |

## Cases

| Case | Description | Turns | Pass |
|---|---|---|---|
| redis_001 | Seat pending + strong confirm after session reload | action_prepare -> pending_action | PASS |
| redis_002 | Weak confirmation with pending_confirmation focus  | action_prepare -> pending_action | PASS |
| redis_003 | Pending clarification persists across reload | clarification -> action_prepare | PASS |
| redis_004 | RAG interruption preserves pending, focus changes  | action_prepare -> general_chat -> clarification | PASS |
| redis_005 | Expired pending returns expired after reload | action_prepare -> general_chat -> simple_rule -> clarificati | PASS |
