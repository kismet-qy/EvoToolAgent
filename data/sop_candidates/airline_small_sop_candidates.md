# SOP Candidates — airline_small

**总计**: 18 SOP candidates

| SOP ID | Task Type | Intent | Category | Tool Sequence | Success | Avg LLM Calls | Avg Tokens | Avg Latency (ms) | Response Obligations |
|--------|-----------|--------|----------|---------------|---------|---------------|------------|------------------|----------------------|
| sop_airline_cancel_order_execute_9c219ac2 | cancel_order | execute | normal | get_order_info -> calculate_refund -> cancel_order | 9 | 4.1 | 2264 | 4309 | N/A |
| sop_airline_cancel_order_execute_af9ccc30 | cancel_order | execute | policy_conflict | get_order_info -> calculate_refund -> cancel_order | 9 | 5.0 | 2893 | 5193 | explain_policy_reason |
| sop_airline_order_lookup_execute_017480e5 | order_lookup | execute | abnormal | get_order_info | 8 | 2.4 | 972 | 2233 | explain_abnormal_state |
| sop_airline_order_lookup_execute_7db6e5ea | order_lookup | execute | policy_conflict | get_order_info | 5 | 2.4 | 1073 | 2601 | explain_policy_reason |
| sop_airline_cancel_order_execute_1c5d3709 | cancel_order | execute | boundary | get_order_info -> calculate_refund -> cancel_order | 4 | 4.2 | 2419 | 4090 | N/A |
| sop_airline_flight_lookup_query_only_cd472cb9 | flight_lookup | query_only | query | get_order_info -> get_flight_info | 3 | 3.0 | 1493 | 3228 | answer_query_without_state_change |
| sop_airline_refund_inquiry_query_only_4a3cf27b | refund_inquiry | query_only | query | calculate_refund | 3 | 2.0 | 820 | 1865 | answer_query_without_state_change |
| sop_airline_refund_inquiry_need_confirmation_43f7afb9 | refund_inquiry | need_confirmation | boundary | get_order_info -> calculate_refund | 3 | 3.3 | 1736 | 3477 | ask_user_confirmation_before_state_change |
| sop_airline_cancel_order_execute_4713fa7f | cancel_order | execute | normal | get_user_info -> get_order_info -> calculate_refund -> cancel_order | 2 | 5.0 | 2876 | 5067 | N/A |
| sop_airline_refund_inquiry_need_confirmation_0dd58836 | refund_inquiry | need_confirmation | normal | get_order_info -> calculate_refund | 2 | 4.0 | 2148 | 3894 | ask_user_confirmation_before_state_change |
| sop_airline_cancel_order_execute_fbe7ad2a | cancel_order | execute | normal | get_order_info -> get_flight_info -> calculate_refund -> cancel_order | 2 | 5.0 | 3054 | 5086 | N/A |
| sop_airline_order_lookup_query_only_243376c6 | order_lookup | query_only | query | get_order_info | 2 | 2.0 | 808 | 1704 | answer_query_without_state_change |
| sop_airline_refund_inquiry_execute_bb2fe308 | refund_inquiry | execute | policy_conflict | get_order_info -> calculate_refund | 1 | 4.0 | 2131 | 4500 | explain_policy_reason |
| sop_airline_refund_inquiry_query_only_016ded72 | refund_inquiry | query_only | query | get_order_info -> calculate_refund | 1 | 3.0 | 1474 | 3133 | answer_query_without_state_change |
| sop_airline_general_tool_task_query_only_7b299cdb | general_tool_task | query_only | query | get_order_info -> get_user_info | 1 | 3.0 | 1384 | 3119 | answer_query_without_state_change |
| sop_airline_order_lookup_query_only_13fb9e72 | order_lookup | query_only | abnormal | get_order_info | 1 | 2.0 | 754 | 1573 | explain_abnormal_state |
| sop_airline_general_tool_task_query_only_fb942b97 | general_tool_task | query_only | abnormal | get_user_info | 1 | 3.0 | 1244 | 2748 | explain_abnormal_state |
| sop_airline_refund_inquiry_need_confirmation_18e366c3 | refund_inquiry | need_confirmation | boundary | calculate_refund | 1 | 2.0 | 836 | 2051 | ask_user_confirmation_before_state_change |

