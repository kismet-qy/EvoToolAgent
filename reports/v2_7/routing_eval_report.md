# routing Eval Report

**Generated**: 2026-05-24T14:44:17.476490+00:00

**Backend**: app.routing.llm_router.route_message_dry_run

## Summary

| Metric | Value |
|---|---|
| Total | 60 |
| Runnable | 60 |
| Planned | 0 |
| Passed | 56 |
| Failed | 4 |
| Pass Rate (runnable) | 93.3% |

## Failed Cases

- **rt_v27_028**: route: expected clarification, got business_tool; workflow: expected unknown, got refund; is_write_action: False != True; requires_confirmation: False != True
- **rt_v27_029**: route: expected clarification, got business_tool; workflow: expected unknown, got seat; is_write_action: False != True; requires_confirmation: False != True
- **rt_v27_030**: route: expected clarification, got business_tool; workflow: expected unknown, got upgrade; is_write_action: False != True; requires_confirmation: False != True
- **rt_v27_060**: route: expected clarification, got business_tool; workflow: expected unknown, got refund; is_write_action: False != True; requires_confirmation: False != True
