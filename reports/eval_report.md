# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-27T11:06:12.040448+00:00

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
| 1 | General chat capability | PASS | — | — | trace_469554cc9754 |
| 2 | Order query | PASS | — | — | trace_12382a70dc15 |
| 3 | Flight query by flight_no | PASS | — | — | trace_08d077f6de97 |
| 4 | Seat list | PASS | — | — | trace_b4ae8287e01d, trace_38d269eccdae |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_e331049c13e2 |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_e36baaf6cdef |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_18d0fff82ab6, trace_26241b828b11 |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_d40a687d9037 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_992002a8838f, trace_f6bbd379a8b0 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_704a64b193e6 |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_40ed737df984, trace_43df960cb6a3 |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_3a03f7aaf07f |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_d133feffa809 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_0c6aa56fd2ba |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_daaa77826d81, trace_49c92d6084cc |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_02d5933456d2 |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_33d6ce34bf20 |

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

