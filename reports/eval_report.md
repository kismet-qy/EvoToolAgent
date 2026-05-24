# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-24T14:45:45.096354+00:00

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
| 1 | General chat capability | PASS | — | — | trace_0da6a5f191e4 |
| 2 | Order query | PASS | — | — | trace_beb03c7aaa38 |
| 3 | Flight query by flight_no | PASS | — | — | trace_83099e6ba657 |
| 4 | Seat list | PASS | — | — | trace_4f71e362140c, trace_73a26816e6c4 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_33a59d3112c5 |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_bf5f9a88b498 |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_e5ab45a6395d, trace_28ab704ac87b |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_86a2fe3b2d54 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_4eae71ab0ffa, trace_c60f160afdb9 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_dc94ee4b0507 |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_c04345d829c4, trace_21c3c0bd12a4 |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_fd7c87dda937 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_14b714429354 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_3233a167f0b7 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_08de523fc328, trace_28e3cd59e62f |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_4fafc8e603db |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_c5bec5b1fdbb |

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

