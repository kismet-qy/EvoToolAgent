# SOP Memory — airline_small

**Total SOPs**: 17

## By Task Type

| Task Type | Count |
|-----------|-------|
| cancel_order | 4 |
| flight_lookup | 1 |
| general_tool_task | 2 |
| order_lookup | 4 |
| refund_inquiry | 6 |

## By Intent Level

| Intent Level | Count |
|-------------|-------|
| execute | 7 |
| need_confirmation | 3 |
| query_only | 7 |

## By Category

| Category | Count |
|----------|-------|
| abnormal | 3 |
| boundary | 3 |
| normal | 3 |
| policy_conflict | 3 |
| query | 5 |

## All SOPs

| SOP ID | Task Type | Intent | Category | Tool Sequence | Success | Avg LLM Calls | Avg Tokens | Avg Latency (ms) | Status |
|--------|-----------|--------|----------|---------------|---------|---------------|------------|------------------|--------|
| sop_airline_cancel_order_execute_9c219ac2 | cancel_order | execute | normal | get_order_info -> calculate_refund -> cancel_order | 12 | 4.0 | 2173 | 4459 | candidate |
| sop_airline_cancel_order_execute_af9ccc30 | cancel_order | execute | policy_conflict | get_order_info -> calculate_refund -> cancel_order | 9 | 5.0 | 2902 | 5457 | candidate |
| sop_airline_order_lookup_execute_017480e5 | order_lookup | execute | abnormal | get_order_info | 8 | 2.4 | 973 | 2296 | candidate |
| sop_airline_order_lookup_execute_7db6e5ea | order_lookup | execute | policy_conflict | get_order_info | 5 | 2.2 | 965 | 2518 | candidate |
| sop_airline_cancel_order_execute_1c5d3709 | cancel_order | execute | boundary | get_order_info -> calculate_refund -> cancel_order | 4 | 4.2 | 2370 | 4538 | candidate |
| sop_airline_flight_lookup_query_only_cd472cb9 | flight_lookup | query_only | query | get_order_info -> get_flight_info | 3 | 3.0 | 1500 | 3422 | candidate |
| sop_airline_refund_inquiry_query_only_4a3cf27b | refund_inquiry | query_only | query | calculate_refund | 3 | 2.0 | 822 | 2108 | candidate |
| sop_airline_refund_inquiry_need_confirmation_43f7afb9 | refund_inquiry | need_confirmation | boundary | get_order_info -> calculate_refund | 3 | 3.0 | 1453 | 3476 | candidate |
| sop_airline_refund_inquiry_need_confirmation_0dd58836 | refund_inquiry | need_confirmation | normal | get_order_info -> calculate_refund | 2 | 3.5 | 1794 | 3543 | candidate |
| sop_airline_order_lookup_query_only_243376c6 | order_lookup | query_only | query | get_order_info | 2 | 2.0 | 808 | 1756 | candidate |
| sop_airline_cancel_order_execute_4713fa7f | cancel_order | execute | normal | get_user_info -> get_order_info -> calculate_refund -> cancel_order | 1 | 5.0 | 2894 | 6882 | candidate |
| sop_airline_refund_inquiry_execute_bb2fe308 | refund_inquiry | execute | policy_conflict | get_order_info -> calculate_refund | 1 | 4.0 | 2179 | 5196 | candidate |
| sop_airline_refund_inquiry_query_only_016ded72 | refund_inquiry | query_only | query | get_order_info -> calculate_refund | 1 | 3.0 | 1506 | 3859 | candidate |
| sop_airline_general_tool_task_query_only_7b299cdb | general_tool_task | query_only | query | get_order_info -> get_user_info | 1 | 3.0 | 1378 | 3115 | candidate |
| sop_airline_order_lookup_query_only_13fb9e72 | order_lookup | query_only | abnormal | get_order_info | 1 | 2.0 | 754 | 1906 | candidate |
| sop_airline_general_tool_task_query_only_fb942b97 | general_tool_task | query_only | abnormal | get_user_info | 1 | 3.0 | 1248 | 3089 | candidate |
| sop_airline_refund_inquiry_need_confirmation_18e366c3 | refund_inquiry | need_confirmation | boundary | calculate_refund | 1 | 2.0 | 832 | 1688 | candidate |

