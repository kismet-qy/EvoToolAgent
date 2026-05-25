# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-25T05:30:44.852304+00:00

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
| 1 | General chat capability | PASS | — | — | trace_71db14865e31 |
| 2 | Order query | PASS | — | — | trace_77376c95ea9f |
| 3 | Flight query by flight_no | PASS | — | — | trace_aa42cca64758 |
| 4 | Seat list | PASS | — | — | trace_6c0a20855226, trace_b1859f252972 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_050151d90983 |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_2b35cb474c8c |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_122279fc2cc8, trace_0cb8e510f87b |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_fde532c2f9a8 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_ce2cd39f0ba6, trace_845137e054ca |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_ebfbfa45c33e |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_471f4f98e594, trace_428392a40696 |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_5c9abaaf3465 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_a62c36de3452 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_d8336c4e2040 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_b16728aa2e33, trace_e05a1c969a89 |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_27551828063f |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_9b4b60e31b75 |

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

