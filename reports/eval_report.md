# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-24T05:09:28.107782+00:00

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
| 1 | General chat capability | PASS | — | — | trace_f14ca57c4ef7 |
| 2 | Order query | PASS | — | — | trace_e0c06bd6fe9b |
| 3 | Flight query by flight_no | PASS | — | — | trace_2ac75d4ff281 |
| 4 | Seat list | PASS | — | — | trace_b63bce5303f6, trace_c3b789bb3910 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_23ce2ad74389 |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_f5b00f2517f4 |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_940db04e4512, trace_ed8626d67266 |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_5f0e0abe1f19 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_d0840d14909a, trace_a0d945a74a20 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_428b92f7c130 |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_d8a954a29f66, trace_ee7c84c35243 |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_c3579c4cb412 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_bb0bd337d1c9 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_d0ec8e041af8 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_0e7924939426, trace_e147a115d28c |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_4ad8cd34b6d4 |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_3beb0ff45b3d |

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

