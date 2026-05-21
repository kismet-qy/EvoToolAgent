# SOP Memory — airline_complex

**Total SOPs**: 7

## By Task Type

| Task Type | Count |
|-----------|-------|
| cancel_order | 3 |
| order_lookup | 1 |
| refund_inquiry | 3 |

## By Intent Level

| Intent Level | Count |
|-------------|-------|
| execute | 5 |
| need_confirmation | 2 |

## By Category

| Category | Count |
|----------|-------|
| unknown | 7 |

## All SOPs

| SOP ID | Task Type | Intent | Category | Tool Sequence | Success | Avg LLM Calls | Avg Tokens | Avg Latency (ms) | Status |
|--------|-----------|--------|----------|---------------|---------|---------------|------------|------------------|--------|
| sop_airline_cancel_order_execute_3c072862 | cancel_order | execute | unknown | get_order_info -> calculate_refund -> cancel_order | 10 | 4.1 | 2218 | 4188 | candidate |
| sop_airline_refund_inquiry_need_confirmation_caee33cd | refund_inquiry | need_confirmation | unknown | get_order_info -> calculate_refund | 6 | 3.2 | 1599 | 3553 | candidate |
| sop_airline_order_lookup_execute_45a8e3f8 | order_lookup | execute | unknown | get_order_info | 6 | 2.2 | 909 | 2314 | candidate |
| sop_airline_refund_inquiry_need_confirmation_23ec9863 | refund_inquiry | need_confirmation | unknown | calculate_refund | 5 | 2.4 | 1100 | 2773 | candidate |
| sop_airline_cancel_order_execute_6e1846ac | cancel_order | execute | unknown | get_user_info -> get_order_info -> calculate_refund -> cancel_order | 1 | 6.0 | 3708 | 6407 | candidate |
| sop_airline_cancel_order_execute_42070e1d | cancel_order | execute | unknown | get_order_info -> get_flight_info -> calculate_refund -> cancel_order | 1 | 5.0 | 3051 | 6036 | candidate |
| sop_airline_refund_inquiry_execute_79ab7946 | refund_inquiry | execute | unknown | get_order_info -> calculate_refund | 1 | 3.0 | 1560 | 4404 | candidate |

