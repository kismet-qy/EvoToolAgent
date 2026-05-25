# Order-aware RAG V2 Eval Report

**Generated**: 2026-05-25T10:58:56.128976+00:00

## Summary

| Metric | Value |
|---|---|
| Total | 10 |
| Passed | 10 |
| Failed | 0 |
| Order RAG Gate Allowed | 5 |
| Expected Allowed → Actually Allowed | 5/5 |

## Cases

| Case | Description | Message | Expect RAG | Route | Scenario | Gate | Pass |
|---|---|---|---|---|---|---|---|
| oar_001 | Allowed: order_001 meal query | order_001 有餐食吗 | True | offline_flight_rag | order_aware_rag | True | PASS |
| oar_002 | Allowed: order_001 baggage query | order_001 行李能带多少 | True | offline_flight_rag | order_aware_rag | True | PASS |
| oar_003 | Allowed: order_001 aircraft query | order_001 是什么机型 | True | offline_flight_rag | order_aware_rag | True | PASS |
| oar_004 | Allowed: order_001 delay query | order_001 延误了怎么办 | True | offline_flight_rag | order_aware_rag | True | PASS |
| oar_005 | Allowed: order_001 meal query with execu | order_001 有餐食吗？如果能查到就告诉我餐食内容，不要帮我办理任何操作。 | True | offline_flight_rag | order_aware_rag | True | PASS |
| oar_006 | Denied: cancel order_001 (write action) | 帮我取消 order_001 | False | action_prepare | action_prepare | False | PASS |
| oar_007 | Denied: change seat for order_001 (write | 帮我把 order_001 换到 14A | False | action_prepare | action_prepare | False | PASS |
| oar_008 | Denied: refund query for order_001 (writ | order_001 退票能退多少钱 | False | scenario_agent | refund_advice | False | PASS |
| oar_009 | Denied: confirmation message | 确认 | False | pending_action | None | False | PASS |
| oar_010 | Denied: non-existent order_id | order_999 有餐食吗 | False | scenario_agent | general_query | False | PASS |
