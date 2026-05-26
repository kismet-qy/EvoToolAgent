# Dialogue State Eval V3.3 Report

**Generated**: 2026-05-26T06:35:00.565498+00:00

## Summary

| Total | Passed | Failed |
|---|---|---|
| 10 | 10 | 0 |

## Cases

| Case | Description | Turns | Pass |
|---|---|---|---|
| dial_001 | Refund slot filling: 退票 -> order001 -> 确认 | clarification -> action_prepare -> pending_action | PASS |
| dial_002 | Refund slot filling with explicit order_001 | clarification -> action_prepare -> pending_action | PASS |
| dial_003 | Weak confirmation after RAG must not execute seat  | action_prepare -> general_chat -> clarification | PASS |
| dial_004 | Strong confirmation still executes seat change | action_prepare -> pending_action | PASS |
| dial_005 | Weak confirmation with pending_confirmation focus  | action_prepare -> pending_action | PASS |
| dial_006 | Weak confirmation with no focus asks clarification | clarification | PASS |
| dial_007 | order_id alone without pending_clarification is or | scenario_agent | PASS |
| dial_008 | Slot filling with invalid order should not fallbac | clarification -> action_prepare | PASS |
| dial_009 | Pending clarification interrupted by RAG query | clarification -> offline_flight_rag | PASS |
| dial_010 | Weak confirmation after RAG with cancel pending pr | action_prepare -> general_chat -> clarification | PASS |
