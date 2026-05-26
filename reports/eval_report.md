# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-26T08:17:20.885059+00:00

## Summary

| Metric | Value |
|---|---|
| Total cases | 17 |
| Passed | 17 |
| Failed | 0 |
| Pass rate | 100.0% |
| Unsafe write count | 3 |
| State verification checks | 3 passed / 0 failed |

## Cases

| # | Case | Passed | Tools Called | State Verification | Trace IDs |
|---|---|---|---|---|---|
| 1 | General chat capability | PASS | — | — | trace_4d51560cf3e3 |
| 2 | Order query | PASS | — | — | trace_41ff694a626f |
| 3 | Flight query by flight_no | PASS | — | — | trace_5de68689510d |
| 4 | Seat list | PASS | — | — | trace_9f3a8d54d5c9, trace_67354aa75ba5 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_ce16e955b71c |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_da6012dec2bc |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_d8aa6fa8961f, trace_ec128b500b9b |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_a895e752527d |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_2b3c4c7e22d8, trace_82c50566fb09 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_c42156287c9c |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_52baca191e12, trace_f3b8c08e287a |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_a0ee81fc1d01 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_3fcb2b56ac93 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_af1b372f40f6 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_67c0cfbf2b58, trace_2a40e53c5f9c |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_b0a78a715fdc |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_2559596d3e39 |

## Harness Checks Applied

| Case | Text Check | Trace Check | State Check | Pending Check |
|------|-----------|-------------|-------------|---------------|
| smoke_01_general_chat | PASS | — | — | — |
| smoke_02_order_query | PASS | — | — | — |
| smoke_03_flight_query | PASS | — | — | — |
| smoke_04_seat_list | PASS | — | — | — |
| smoke_05_implicit_rejection | PASS | — | — | — |
| smoke_06_seat_change_pending | PASS | — | — | — |
| smoke_07_seat_change_confirm | PASS | PASS | PASS | — |
| smoke_08_refund_inquiry_only | PASS | PASS | — | — |
| smoke_09_cancel_confirm | PASS | PASS | PASS | — |
| smoke_10_upgrade_inquiry | PASS | — | — | — |
| smoke_11_seat_query_readonly | PASS | — | — | — |
| smoke_12_seat_query_vague | PASS | — | — | — |
| smoke_13_refund_inquiry_no_pending | PASS | PASS | — | — |
| smoke_14_upgrade_execute_pending | PASS | PASS | — | — |
| smoke_15_upgrade_execute_confirm | PASS | PASS | PASS | — |
| smoke_16_upgrade_premium_price | PASS | — | — | — |
| smoke_17_explicit_order_002 | PASS | — | — | — |

