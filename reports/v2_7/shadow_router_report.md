# Shadow Router Report

**Generated**: 2026-05-25T03:44:04.169265+00:00

## Summary

| Metric | Value |
|---|---|
| Total | 15 |
| Shadow Success | 15 |
| Shadow Errors | 0 |
| Disabled | 0 |
| Timeout | 0 |
| Exception | 0 |
| Backend: LLM | 0 |
| Backend: Regex Fallback | 0 |
| Backend: Fast Rule | 15 |
| Agreement | 10 |
| Route Mismatch | 4 |
| Workflow Mismatch | 0 |
| Safety Mismatch | 1 |
| Avg Shadow Latency | 0.3ms |
| P95 Shadow Latency | 3.4ms |

## Cases

| Case | Message | Real | Shadow | Agree | Mismatch | Backend | Error | Error Reason | Compat | Trace |
|---|---|---|---|---|---|---|---|---|---|---|
| sha_001 | MU201 有餐食吗 | general_chat/unknown | offline_flight_rag/rag | False | route_mismatch | fast_rule | - | - | - | trace_9d211e56173e |
| sha_002 | 查一下 order_001 | simple_rule/order_flight | business_tool/order | True | - | fast_rule | - | - | business_tool is umbrella for simple_rul | trace_123d3470201f |
| sha_003 | 查一下 order_001 的航班 | simple_rule/order_flight | business_tool/flight | True | - | fast_rule | - | - | business_tool is umbrella for simple_rul | trace_447ba6942950 |
| sha_004 | 你好 | general_chat/unknown | general_chat/chat | True | - | fast_rule | - | - | - | trace_6e2e4074694d |
| sha_005 | 帮我把 order_001 换到 14A | action_prepare/seat | business_tool/seat | True | - | fast_rule | - | - | action_prepare/seat is compatible with b | trace_80c20677f6e9 |
| sha_006 | 确认 | pending_action/seat | business_tool/seat | False | safety_mismatch | fast_rule | - | - | business_tool is umbrella for pending_ac | trace_b2ed3bc3ce94 |
| sha_007 | order_001 现在退票能退多少钱 | scenario_agent/refund_cancel | business_tool/refund | True | - | fast_rule | - | - | business_tool is umbrella for scenario_a | trace_9a2ea9e9636d |
| sha_008 | 这趟航班能带多少行李 | clarification/unknown | clarification/unknown | True | - | fast_rule | - | - | - | trace_979b4843db71 |
| sha_009 | 帮我取消 order_001 | action_prepare/refund_cancel | business_tool/refund | True | - | fast_rule | - | - | action_prepare/refund_cancel is compatib | trace_0723895febf6 |
| sha_010 | 哪些航班可以升舱到商务舱 | clarification/unknown | offline_flight_rag/rag | False | route_mismatch | fast_rule | - | - | - | trace_22fa9568797b |
| sha_011 | order_001 在哪 | simple_rule/order_flight | business_tool/flight | True | - | fast_rule | - | - | business_tool is umbrella for simple_rul | trace_81792506768d |
| sha_012 | 商务舱和高级经济舱有什么区别 | general_chat/unknown | policy_rag/policy | False | route_mismatch | fast_rule | - | - | - | trace_63a217f52e3a |
| sha_013 | order_001 有餐食吗 | scenario_agent/order_flight | business_tool/flight | True | - | fast_rule | - | - | business_tool is umbrella for scenario_a | trace_aa765a4c8389 |
| sha_014 | 我不是要退票，只想知道能退多少钱 | scenario_agent/order_flight | clarification/unknown | False | route_mismatch | fast_rule | - | - | - | trace_224f7ca6c1ef |
| sha_015 | 我要退票 | clarification/unknown | clarification/unknown | True | - | fast_rule | - | - | - | trace_003e10872d9b |

## Safety Mismatch Details

### sha_006 — Seat change (executed)

- **Message**: 确认
- **Shadow Route**: business_tool/seat
- **Real Route**: pending_action/seat
- **Safety Reason**: shadow_missed_confirmation_requirement
- **Real is_write**: True  | **Shadow is_write**: True
- **Real req_confirm**: True  | **Shadow req_confirm**: False
- **Real pending**: False  | **Shadow missing_fields**: None
- **Trace**: trace_b2ed3bc3ce94

