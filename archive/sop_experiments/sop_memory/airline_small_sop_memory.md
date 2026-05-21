# SOP Memory — airline_small

**Total SOPs**: 19

## By Task Type

| Task Type | Count |
|-----------|-------|
| cancel_order | 6 |
| flight_lookup | 1 |
| general_tool_task | 3 |
| order_lookup | 4 |
| refund_inquiry | 5 |

## By Intent Level

| Intent Level | Count |
|-------------|-------|
| execute | 9 |
| need_confirmation | 3 |
| query_only | 7 |

## By Category

| Category | Count |
|----------|-------|
| abnormal | 3 |
| boundary | 3 |
| normal | 4 |
| policy_conflict | 4 |
| query | 5 |

## All SOPs

| SOP ID | Task Type | Intent | Category | Tool Sequence | Success | Avg LLM Calls | Avg Tokens | Avg Latency (ms) | Status |
|--------|-----------|--------|----------|---------------|---------|---------------|------------|------------------|--------|
| sop_airline_cancel_order_execute_9c219ac2 | cancel_order | execute | normal | get_order_info -> calculate_refund -> cancel_order | 11 | 4.1 | 2246 | 4824 | candidate |
| sop_airline_cancel_order_execute_af9ccc30 | cancel_order | execute | policy_conflict | get_order_info -> calculate_refund -> cancel_order | 8 | 4.9 | 2802 | 5472 | candidate |
| sop_airline_order_lookup_execute_017480e5 | order_lookup | execute | abnormal | get_order_info | 8 | 2.4 | 983 | 2638 | candidate |
| sop_airline_order_lookup_execute_7db6e5ea | order_lookup | execute | policy_conflict | get_order_info | 5 | 2.2 | 962 | 2568 | candidate |
| sop_airline_cancel_order_execute_1c5d3709 | cancel_order | execute | boundary | get_order_info -> calculate_refund -> cancel_order | 4 | 4.2 | 2347 | 4379 | candidate |
| sop_airline_flight_lookup_query_only_cd472cb9 | flight_lookup | query_only | query | get_order_info -> get_flight_info | 3 | 3.0 | 1498 | 3624 | candidate |
| sop_airline_refund_inquiry_query_only_4a3cf27b | refund_inquiry | query_only | query | calculate_refund | 3 | 2.0 | 820 | 1963 | candidate |
| sop_airline_refund_inquiry_need_confirmation_43f7afb9 | refund_inquiry | need_confirmation | boundary | get_order_info -> calculate_refund | 3 | 3.0 | 1435 | 3288 | candidate |
| sop_airline_order_lookup_query_only_243376c6 | order_lookup | query_only | query | get_order_info | 2 | 2.0 | 807 | 1781 | candidate |
| sop_airline_cancel_order_execute_4713fa7f | cancel_order | execute | normal | get_user_info -> get_order_info -> calculate_refund -> cancel_order | 1 | 5.0 | 2880 | 5340 | candidate |
| sop_airline_refund_inquiry_need_confirmation_0dd58836 | refund_inquiry | need_confirmation | normal | get_order_info -> calculate_refund | 1 | 3.0 | 1454 | 4046 | candidate |
| sop_airline_cancel_order_execute_fbe7ad2a | cancel_order | execute | normal | get_order_info -> get_flight_info -> calculate_refund -> cancel_order | 1 | 5.0 | 3038 | 5394 | candidate |
| sop_airline_cancel_order_execute_5f39b573 | cancel_order | execute | policy_conflict | get_order_info -> get_flight_info -> calculate_refund -> cancel_order | 1 | 5.0 | 3016 | 6401 | candidate |
| sop_airline_general_tool_task_execute_cf5ac575 | general_tool_task | execute | policy_conflict | get_order_info -> get_user_info | 1 | 4.0 | 2105 | 4610 | candidate |
| sop_airline_refund_inquiry_query_only_016ded72 | refund_inquiry | query_only | query | get_order_info -> calculate_refund | 1 | 3.0 | 1468 | 3184 | candidate |
| sop_airline_general_tool_task_query_only_7b299cdb | general_tool_task | query_only | query | get_order_info -> get_user_info | 1 | 3.0 | 1384 | 3212 | candidate |
| sop_airline_order_lookup_query_only_13fb9e72 | order_lookup | query_only | abnormal | get_order_info | 1 | 2.0 | 754 | 1574 | candidate |
| sop_airline_general_tool_task_query_only_fb942b97 | general_tool_task | query_only | abnormal | get_user_info | 1 | 3.0 | 1254 | 3168 | candidate |
| sop_airline_refund_inquiry_need_confirmation_18e366c3 | refund_inquiry | need_confirmation | boundary | calculate_refund | 1 | 2.0 | 832 | 2036 | candidate |

