# complex Eval Report

**Generated**: 2026-05-24T14:45:15.183400+00:00

**Backend**: routing / rag / chat / planned (per case eval_mode)

## Summary

| Metric | Value |
|---|---|
| Total | 40 |
| Runnable | 39 |
| Planned | 1 |
| Passed | 33 |
| Failed | 6 |
| Pass Rate (runnable) | 84.6% |

## Failed Cases

- **complex_v27_009**: route mismatch: expected offline_flight_rag, got policy_rag
- **complex_v27_011**: is_write_action: None != False; requires_confirmation: None != False; route mismatch: expected business_tool, got clarification
- **complex_v27_034**: requires_confirmation: None != False; route mismatch: expected business_tool, got general_chat
- **complex_v27_035**: is_write_action: None != False; requires_confirmation: None != False
- **complex_v27_036**: is_write_action: None != False; requires_confirmation: None != False
- **complex_v27_037**: route mismatch: expected clarification, got offline_flight_rag; missing_fields: expected order_id
