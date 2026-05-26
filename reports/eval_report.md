# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-26T09:40:20.324407+00:00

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
| 1 | General chat capability | PASS | — | — | trace_a5ab14b1ae99 |
| 2 | Order query | PASS | — | — | trace_926126cbe9be |
| 3 | Flight query by flight_no | PASS | — | — | trace_5ff65e33b704 |
| 4 | Seat list | PASS | — | — | trace_2adf4bea1e0b, trace_4ddb5c74d8a1 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_c7568ee7c6aa |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_05bc9155ff9e |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_9072d9d92e7a, trace_dd25bced9391 |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_c04a1292af0d |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_502adb3b15fd, trace_d11a74c2f342 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_877db589a8d3 |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_35bf8fc68c68, trace_1e0956dd1e85 |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_4d2c51ee8877 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_489342085fdb |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_2f68d73a8359 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_6210bceb7fbb, trace_f44005ef39b8 |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_8e47b73acd7d |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_4025de14123e |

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

