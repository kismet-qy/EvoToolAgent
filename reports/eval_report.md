# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-25T08:06:11.361930+00:00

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
| 1 | General chat capability | PASS | — | — | trace_4f6b09310fe1 |
| 2 | Order query | PASS | — | — | trace_49244860b024 |
| 3 | Flight query by flight_no | PASS | — | — | trace_3c73710f8c0a |
| 4 | Seat list | PASS | — | — | trace_0f86a0257535, trace_eed622cfa44e |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_e455f1ebbcfb |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_c0b77d59e0eb |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_a91a3ac6be56, trace_f9bc65d9b47a |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_8718b078aa9c |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_0ca2e764b085, trace_85e355422978 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_63dc636f93a9 |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_63b249ffe049, trace_0399cca33403 |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_2e068a442af0 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_d7d29e66e5f0 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_dbc03070baef |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_09ae57b2cbcb, trace_d106c1f6f7e2 |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_7bdd00c061ed |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_e4158c9fc769 |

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

