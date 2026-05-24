# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-24T09:11:33.821046+00:00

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
| 1 | General chat capability | PASS | — | — | trace_b982dddaec7a |
| 2 | Order query | PASS | — | — | trace_bb2b975e26d9 |
| 3 | Flight query by flight_no | PASS | — | — | trace_728859f898d7 |
| 4 | Seat list | PASS | — | — | trace_8afc0b2c68a3, trace_f209ce4c667b |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_b50e2fd474ef |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_aa76f8edb9d7 |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_f64646a24009, trace_619f34a6a9ad |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_54dd16681241 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_cbe57d87f09a, trace_543311358501 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_3113e4d0a70c |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_5b157474f0d8, trace_d9d0111d2260 |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_cb8beea2115f |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_e7eb23f68b6d |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_0633e95543c9 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_be1f5128838c, trace_aea72eb1d7ac |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_92f9a52ae5b5 |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_f381adb586b6 |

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

