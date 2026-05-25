# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-25T10:59:46.743070+00:00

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
| 1 | General chat capability | PASS | — | — | trace_094037fa1c80 |
| 2 | Order query | PASS | — | — | trace_a40f84a8b0a8 |
| 3 | Flight query by flight_no | PASS | — | — | trace_e41eff65c58b |
| 4 | Seat list | PASS | — | — | trace_6ccbb84b8fbe, trace_328e8d833e78 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_e75041c93664 |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_1936a4c297c7 |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_611ca80c07bd, trace_01858136b510 |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_3048bbabb499 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_f9f39e490fa8, trace_d7a4b4c9a298 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_06914fa685f2 |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_7c747f09d6d8, trace_d5e762f0963b |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_c43f0acf34b3 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_f321fc04dc76 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_a5085f1020b3 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_242d469d8f99, trace_3ad67d157105 |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_9d2b64f6aab0 |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_84316ac72cee |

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

