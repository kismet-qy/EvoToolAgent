# Redis Session Eval V3.5 Report

**Generated**: 2026-05-26T09:49:33.187052+00:00

**Redis backend**: redis://localhost:6379/0

## Summary

| Total | Passed | Failed |
|---|---|---|
| 5 | 4 | 1 |

## Cases

| Case | Description | Turns | Pass |
|---|---|---|---|
| redis_001 | Seat pending + strong confirm after session reload | action_prepare -> pending_action | PASS |
| redis_002 | Weak confirmation with pending_confirmation focus  | action_prepare -> pending_action | PASS |
| redis_003 | Pending clarification persists across reload | pending_action -> scenario_agent | PASS |
| redis_004 | RAG interruption preserves pending, focus changes  | clarification -> general_chat -> general_chat | FAIL |
| redis_005 | Expired pending returns expired after reload | action_prepare -> general_chat -> simple_rule -> clarificati | PASS |
