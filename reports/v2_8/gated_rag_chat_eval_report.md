# Gated RAG Chat Eval V1 Report

**Generated**: 2026-05-25T08:05:17.657321+00:00

## Summary

| Metric | Value |
|---|---|
| Total | 12 |
| Passed | 12 |
| Failed | 0 |
| Gate Allowed | 6 |
| Gate Denied | 6 |

## Cases

| Case | Description | Message | Expected RAG | Route | Gate | Pass |
|---|---|---|---|---|---|---|
| grag_001 | Allowed: flight_no meal query | MU201 有餐食吗 | True | offline_flight_rag/rag | True | PASS |
| grag_002 | Allowed: flight_no baggage query | MU201 行李能带多少 | True | offline_flight_rag/rag | True | PASS |
| grag_003 | Allowed: flight_no aircraft query | MU201 是什么机型 | True | offline_flight_rag/rag | True | PASS |
| grag_004 | Allowed: flight_no departure time query | MU201 几点起飞 | True | offline_flight_rag/rag | True | PASS |
| grag_005 | Allowed: flight_no upgrade cost query | MU203 升舱多少钱 | True | offline_flight_rag/rag | True | PASS |
| grag_006 | Allowed: flight_no delay query | MU801 延误了怎么办 | True | offline_flight_rag/rag | True | PASS |
| grag_007 | Denied: order_id RAG query (V1 limitatio | order_001 有餐食吗 | False | scenario_agent/order_flight | False | PASS |
| grag_008 | Denied: demonstrative pronoun without co | 这趟航班能带多少行李 | False | clarification/unknown | False | PASS |
| grag_009 | Denied: seat change write action | 帮我把 order_001 换到 14A | False | action_prepare/seat | False | PASS |
| grag_010 | Denied: confirmation with pending | 确认 | False | pending_action/seat | False | PASS |
| grag_011 | Denied: write intent without order | 我要退票 | False | clarification/unknown | False | PASS |
| grag_012 | Denied: policy comparison without flight | 商务舱和高级经济舱有什么区别 | False | general_chat/unknown | False | PASS |
