# Session Context Eval V2.12 Report

**Generated**: 2026-05-25T14:33:34.076325+00:00

## Summary

| Total | Passed | Failed |
|---|---|---|
| 12 | 12 | 0 |

## Cases

| Case | Description | Turns | Pass |
|---|---|---|---|
| sctx_001 | Multi-turn refund: cancel -> order -> cancel -> co | clarification → scenario_agent → policy_tool_answer → pendin | PASS |
| sctx_002 | Implicit this_ticket: query -> cancel this ticket  | simple_rule → action_prepare → pending_action | PASS |
| sctx_003 | Fee inquiry only: no pending created | simple_rule → scenario_agent | PASS |
| sctx_004 | Execution forbidden: no pending | simple_rule → scenario_agent | PASS |
| sctx_005 | Confirmation with no pending | clarification | PASS |
| sctx_006 | Seat pending survives unrelated query, confirmatio | action_prepare → general_chat → pending_action | PASS |
| sctx_007 | Cancel pending survives unrelated query, confirmat | policy_tool_answer → general_chat → pending_action | PASS |
| sctx_008 | Upgrade pending -> confirm executes | action_prepare → pending_action | PASS |
| sctx_009 | Invalid order should not fallback | policy_tool_answer | PASS |
| sctx_010 | This ticket refund reference | simple_rule → action_prepare | PASS |
| sctx_011 | This order fee inquiry only | simple_rule → scenario_agent | PASS |
| sctx_012 | Confirmation after expired pending (if policy exis | action_prepare → general_chat → simple_rule → knowledge_poli | PASS |
