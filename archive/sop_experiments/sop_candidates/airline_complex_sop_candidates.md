# SOP Candidates — airline_complex

**总计**: 7 SOP candidates

| SOP ID | Task Type | Intent | Category | Tool Sequence | Success | Avg LLM Calls | Avg Tokens | Avg Latency (ms) | Response Obligations |
|--------|-----------|--------|----------|---------------|---------|---------------|------------|------------------|----------------------|
| sop_airline_cancel_order_execute_3c072862 | cancel_order | execute | unknown | get_order_info -> calculate_refund -> cancel_order | 10 | 4.1 | 2218 | 4188 | N/A |
| sop_airline_refund_inquiry_need_confirmation_caee33cd | refund_inquiry | need_confirmation | unknown | get_order_info -> calculate_refund | 6 | 3.2 | 1599 | 3553 | ask_user_confirmation_before_state_change |
| sop_airline_order_lookup_execute_45a8e3f8 | order_lookup | execute | unknown | get_order_info | 6 | 2.2 | 909 | 2314 | N/A |
| sop_airline_refund_inquiry_need_confirmation_23ec9863 | refund_inquiry | need_confirmation | unknown | calculate_refund | 5 | 2.4 | 1100 | 2773 | ask_user_confirmation_before_state_change |
| sop_airline_cancel_order_execute_6e1846ac | cancel_order | execute | unknown | get_user_info -> get_order_info -> calculate_refund -> cancel_order | 1 | 6.0 | 3708 | 6407 | N/A |
| sop_airline_cancel_order_execute_42070e1d | cancel_order | execute | unknown | get_order_info -> get_flight_info -> calculate_refund -> cancel_order | 1 | 5.0 | 3051 | 6036 | N/A |
| sop_airline_refund_inquiry_execute_79ab7946 | refund_inquiry | execute | unknown | get_order_info -> calculate_refund | 1 | 3.0 | 1560 | 4404 | N/A |

