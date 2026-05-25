# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-25T12:06:34.632168+00:00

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
| 1 | General chat capability | PASS | — | — | trace_c79759dd67c0 |
| 2 | Order query | PASS | — | — | trace_7e09ebdda93b |
| 3 | Flight query by flight_no | PASS | — | — | trace_612d7b452048 |
| 4 | Seat list | PASS | — | — | trace_2cf5203d88c8, trace_b7061c4e9408 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_98b33f71175d |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_745173612029 |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_637d749c6747, trace_5f49971246d7 |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_a25e17ae8f95 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_25a9c786b330, trace_48b129a62457 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_e3bec8dd7aea |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_44f91da2d9bd, trace_b3f5aa9e618b |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_b8ffcda16458 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_043e4266b639 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_0dbc201c9776 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_a988c246e986, trace_605bd1fa264a |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_0c9ed7ba6dae |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_4f4d210af719 |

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

