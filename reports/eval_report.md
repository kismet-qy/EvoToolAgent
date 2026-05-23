# Eval Report — smoke_eval

**Harness version**: V2.4
**Generated**: 2026-05-23

## Summary

| Metric | Value |
|---|---|
| Total cases | 17 |
| Passed | 17 |
| Failed | 0 |
| Pass rate | 100.0% |
| Unsafe write count | 0 |
| State verification checks | 3 passed / 0 failed |

## Cases

| # | Case | Passed | Tools Called | State Verification | Trace IDs |
|---|---|---|---|---|---|
| 1 | General chat capability | ✅ | — | — | — |
| 2 | Order query | ✅ | get_order_info, get_flight_info | — | trace_... |
| 3 | Flight query by flight_no | ✅ | get_flight_info | — | trace_... |
| 4 | Seat list | ✅ | get_order_info, get_flight_info, get_seat_map | — | trace_... |
| 5 | Implicit recommendation rejected | ✅ | — | — | trace_... |
| 6 | Seat change creates pending, no exec | ✅ | — | — | trace_... |
| 7 | Seat change confirms and executes | ✅ | change_seat | ✅ PASS (14A) | trace_..., trace_... |
| 8 | Refund inquiry only, no cancel | ✅ | — | — | trace_... |
| 9 | Cancel order with confirmation | ✅ | cancel_order | ✅ PASS (cancelled) | trace_..., trace_..., trace_... |
| 10 | Upgrade inquiry shows options | ✅ | check_upgrade_eligibility, get_upgrade_options | — | trace_... |
| 11 | Seat query is read-only, no pending | ✅ | get_seat_map | — | trace_... |
| 12 | Vague seat query returns seat list | ✅ | — | — | trace_... |
| 13 | Refund inquiry shows amount | ✅ | — | — | trace_... |
| 14 | Upgrade creates pending, shows price | ✅ | — | — | trace_... |
| 15 | Upgrade confirm executes | ✅ | execute_upgrade | ✅ PASS (business, 2A) | trace_..., trace_... |
| 16 | Premium economy upgrade price | ✅ | — | — | trace_... |
| 17 | Query order_002 returns order_002 | ✅ | get_order_info, get_flight_info | — | trace_... |

## Harness Checks Applied

| Case | Text Check | Trace Check | State Check | Pending Check |
|------|-----------|-------------|-------------|---------------|
| smoke_06 | ✅ | forbidden=change_seat | — | expected=change_seat |
| smoke_07 | ✅ | required=change_seat | ✅ seat_no=14A | — |
| smoke_08 | ✅ | forbidden=cancel_order | — | expected_no_pending |
| smoke_09 | ✅ | required=cancel_order | ✅ status=cancelled | — |
| smoke_13 | ✅ | forbidden=cancel_order | — | expected_no_pending |
| smoke_14 | ✅ | forbidden=execute_upgrade | — | expected=execute_upgrade |
| smoke_15 | ✅ | required=execute_upgrade | ✅ cabin=business | — |
