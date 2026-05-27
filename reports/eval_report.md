# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-27T04:13:53.091063+00:00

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
| 1 | General chat capability | PASS | — | — | trace_676970f304c7 |
| 2 | Order query | PASS | — | — | trace_7a37b4719243 |
| 3 | Flight query by flight_no | PASS | — | — | trace_711e851ceeaa |
| 4 | Seat list | PASS | — | — | trace_b2a191a91ccf, trace_347cfa23cd58 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_faea754642df |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_4cfd7fb3fc70 |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_aaf509681a40, trace_2acb1dbdf75a |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_8b1cde8f84a3 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_b70f56a7dd9d, trace_867a7e75da89 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_9d408857a22f |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_82029eac9b34, trace_a5ca3fd6134d |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_4d20829a79b2 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_b52337b81e4e |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_5fa9480be607 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_e2380cf1bae0, trace_9cf3bfd38877 |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_e9be3820e361 |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_dcda10ebaf10 |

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

