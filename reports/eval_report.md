# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-25T14:34:47.190904+00:00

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
| 1 | General chat capability | PASS | — | — | trace_1f8ba7a4a9e9 |
| 2 | Order query | PASS | — | — | trace_3fa3ed63d68e |
| 3 | Flight query by flight_no | PASS | — | — | trace_111de58d7ed4 |
| 4 | Seat list | PASS | — | — | trace_98173d4dc711, trace_34575d9ae71e |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_37fc69067ec4 |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_c78a07b26cdc |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_ca5c3cc2a9d8, trace_6d9f3803c783 |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_ee4b5e411861 |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_ce88f07b1336, trace_40d779c32112 |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_b69e6a524954 |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_7e0bbcbb05b3, trace_b8174f3fdd1d |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_95e3219e0208 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_cd3ecaf04570 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_f175d6b5022e |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_b6b127d536c1, trace_1edd021f8a23 |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_de7cca101408 |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_38031078a749 |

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

