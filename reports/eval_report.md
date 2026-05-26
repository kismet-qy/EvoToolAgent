# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-26T06:36:35.570493+00:00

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
| 1 | General chat capability | PASS | — | — | trace_5896554ed001 |
| 2 | Order query | PASS | — | — | trace_6537676426a2 |
| 3 | Flight query by flight_no | PASS | — | — | trace_3c61b2e0e7e4 |
| 4 | Seat list | PASS | — | — | trace_de366aba3359, trace_bdfeb80e5e54 |
| 5 | Implicit recommendation rejected | PASS | — | — | trace_dae6625ccccd |
| 6 | Seat change creates pending, does not execute | PASS | — | — | trace_aec108a717dc |
| 7 | Seat change confirms and executes | PASS | change_seat | PASS | trace_3843a628a2a0, trace_7e725fa4a175 |
| 8 | Refund inquiry only, no cancel | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_09dd9c52d14d |
| 9 | Cancel order with confirmation | PASS | calculate_refund, cancel_order, get_flight_info, get_order_info | PASS | trace_31f3ebfba8ea, trace_5b2ce5bc947b |
| 10 | Upgrade inquiry shows options | PASS | — | — | trace_c3b8c7126327 |
| 11 | Seat query is read-only, no pending created | PASS | — | — | trace_9b6fd2d97688, trace_cf86d4014b45 |
| 12 | Vague seat query returns seat list without error | PASS | — | — | trace_cbaa7ab6c490 |
| 13 | Refund inquiry shows amount, no confirmation asked | PASS | calculate_refund, get_flight_info, get_order_info | — | trace_16d9fd940454 |
| 14 | Upgrade execution creates pending, shows price | PASS | check_upgrade_eligibility, get_flight_info, get_order_info, get_upgrade_options | — | trace_1513582bf39e |
| 15 | Upgrade confirm executes and shows success | PASS | check_upgrade_eligibility, execute_upgrade, get_flight_info, get_order_info, get_upgrade_options | PASS | trace_85f06f2d4bcf, trace_38f004433cb0 |
| 16 | Premium economy upgrade shows 300 yuan | PASS | — | — | trace_e7c2b8e690d5 |
| 17 | Query order_002 returns order_002, not order_001 | PASS | — | — | trace_863562685229 |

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

