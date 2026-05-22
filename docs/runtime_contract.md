# EvoToolAgent Runtime Contract V2.0.4

## Architecture

```
User Message → InputNormalizer → IntentRouter → Runtime Dispatcher
                                                    ├─ pending_action → SeatChangeWorkflow
                                                    ├─ action_prepare → SeatChangeWorkflow.prepare
                                                    ├─ simple_rule    → read-only tools
                                                    ├─ knowledge_policy → policy retriever
                                                    ├─ scenario_agent → LLM planning (no writes)
                                                    └─ clarification  → fixed answer

DB/tools = source of truth > session scratchpad > Mem0 (advisory) > LLM (text only)
```

## Module Boundaries

| Module | Must | Must NOT |
|--------|------|----------|
| InputNormalizer | Parse text, extract signals, detect pure confirmation, normalize order/seat | Call tools, decide route, create pending_action, generate answer |
| IntentRouter | Decide route from normalized + session | Call tools, create pending_action, execute writes |
| OrderResolver | Resolve order, verify against DB (P1-P7 priority) | Execute writes, generate final answer |
| SeatChangeWorkflow | Prepare/execute/verify seat changes via state machine | Execute writes outside pending_action flow |
| Mem0 adapter | Store/retrieve advisory memories | Authorize writes, override DB |
| Executor | Execute tools + PolicyChecker + safe errors | Expose raw errors to user |
| Runtime | Own scratchpad, dispatch, cache invalidation, post-write verification | — |
| Response Generator | Turn state into natural language | Claim success without proof, ask confirmation without pending_action |

## Router Priority Table

| Priority | Condition | Route | Write |
|----------|-----------|-------|-------|
| 0 | pure confirm + valid pending | pending_action | Allowed (with guard) |
| 0b | pure confirm + no pending | clarification | Forbidden |
| 1 | booking/rebooking | unsupported | Forbidden |
| 2 | fee/policy inquiry | knowledge_policy | Forbidden |
| 3 | status query | simple_rule | Forbidden |
| 4 | explicit sensitive request | action_prepare | Forbidden |
| 4b | ambiguous seat target | clarification | Forbidden |
| 5 | preference/possibility | policy_tool_answer | Forbidden |
| 6 | complex/multi-goal | scenario_agent | Forbidden |
| 7 | unsupported capability | unsupported_with_context | Forbidden |
| 8 | fallback | clarification | Forbidden |

## Seat Change State Machine

```
prepare → waiting_confirmation → executing → verified_success
                               ↘ executing → verification_failed
```

- `prepare`: Validate seat availability, create `pending_action`.
- `waiting_confirmation`: Wait for user to say "确认".
- `executing`: Run `change_seat` via executor.
- `verified_success`: DB confirms `current_seat == target_seat`.
- `verification_failed`: DB check fails → do not claim success.

## DB Reset Boundary

- `/chat` mode: DB seeded once at startup. No per-turn reset.
- `/eval` mode: DB reset per task (unchanged).
- `change_seat` success persists across chat turns.

## Post-Write Verification

After `change_seat`: re-query `get_order_info`, verify `current_seat == target_seat`.
- Verified: clear caches, mark success.
- Failed: keep pending, do not claim success.

## Response Guards

1. Executable confirmation wording → `pending_action` must exist.
2. Success claim → `change_seat` in `tools_executed` + `write_action_executed=true` + `post_write_verification_passed=true`.
3. Safe errors: never expose raw JSON/stack traces to user.
4. No-pending-action template only for `confirmation_without_pending_action`.

## Safe Error Handling

- Tool execution fails → user sees "工具执行时遇到内部错误" → debug shows `parse_error_type`.
- LLM parse fails → user sees safe error message → debug shows `safe_error_response_applied=true`.
