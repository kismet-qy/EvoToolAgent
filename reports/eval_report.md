# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-26T11:38:51.203477+00:00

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
| 1 | General chat capability | PASS | — | — | trace_0c4699cda27d |
| 2 | Order query | PASS | — | — | trace_4a0a7c986c57 |
| 3 | Flight query by flight_no | PASS | — | — | trace_8bf4c3703b2d |
| 4 | Seat list | PASS | — | — | trace_9a3fd752b0dc, trace_e7ec6ce2ea73 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_23278f903c17 |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_77ec7d24c612 |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_a4acd725ff6f, trace_a52a7eeeb036 |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_26b349d27c14 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_87322518c7fa, trace_fcffaca5ca2e |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_effcf0b46c9a |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_b40e34579a88, trace_874ceef3df54 |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_2b230fd18186 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_30338bfd81ef |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_e10d287d4121 |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_4ec50be899d6, trace_fd68837315d9 |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_7ef5101148b8 |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_ace3f3f2bbf3 |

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

