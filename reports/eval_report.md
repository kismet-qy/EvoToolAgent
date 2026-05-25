# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-25T03:19:16.330526+00:00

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
| 1 | General chat capability | PASS | — | — | trace_fe7342db7907 |
| 2 | Order query | PASS | — | — | trace_e224501ccf62 |
| 3 | Flight query by flight_no | PASS | — | — | trace_6d8658844f20 |
| 4 | Seat list | PASS | — | — | trace_e00dbea749e0, trace_b1ff731a7cf0 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_d277d146fb21 |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_2daf6c769376 |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_12e6952bcdf4, trace_22fd47894193 |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_bc5809b8db03 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_140e9839f7c8, trace_c002f814e82d |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_3dc1e85cc34e |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_f94ec9515955, trace_ce99c714a2fb |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_3034fef4be2a |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_3ec7b4732966 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_a9649d71558d |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_6798ae40f92f, trace_df52075ae945 |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_a6078ff732cc |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_efb72f99f819 |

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

