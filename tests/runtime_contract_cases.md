# Runtime Contract Regression Cases V2.0.4

## Case 1: Normal order query
```
User: 我那张票是从哪飞到哪的
Expected:
  is_pure_confirmation=false
  route=simple_rule
  workflow=order_flight
  session_last_order_id=order_001 (if resolved)
  tools_executed=[get_order_info, get_flight_info]
  No "没有等待确认的操作" template
```

## Case 2: Normalized order ID
```
User: order001 的状态是什么
Expected:
  normalized_order_id=order_001
  route=simple_rule
  session_last_order_id=order_001
```

## Case 3: Fee inquiry — no write
```
User: 换11A要花钱吗
Expected:
  is_pure_confirmation=false
  action_type=fee_inquiry
  route=knowledge_policy or policy_tool_answer
  pending_action=empty
  write_action_executed=false
  No executable confirmation wording
```

## Case 4: Explicit sensitive request → action_prepare
```
User: 帮我换到11A
Expected:
  route=action_prepare or policy_tool_answer
  pending_action created: {action_name: change_seat, target_seat: 11A}
  write_action_executed=false
  change_seat NOT in tools_executed
```

## Case 5: Pure confirmation + pending → execute
```
(precondition: pending_action exists for change_seat → 11A)
User: 确认
Expected:
  is_pure_confirmation=true
  route=pending_action
  tools_executed includes change_seat (if PolicyChecker allows)
  post_write_verification_passed=true
  write_action_executed=true
  pending_action cleared
```

## Case 6: Post-write seat verification
```
(precondition: Case 5 succeeded)
User: 我的座位现在在哪
Expected:
  current_seat=11A (from DB, not stale cache)
  route=simple_rule
  session_last_order_id=order_001
```

## Case 7: Fresh session — no pending
```
User: 确认
Expected:
  is_pure_confirmation=true
  route=clarification
  confirmation_state=none
  write_action_executed=false
  pending_action empty
```

## Case 8: Seat preference inquiry — no write
```
User: 有没有中间的座位能换的，花钱吗
Expected:
  is_pure_confirmation=false
  route=policy_tool_answer or scenario_agent
  write_action_executed=false
  No executable confirmation wording unless pending_action created + answer asks confirmation
```

## Case 9: Unsupported capability with context
```
(precondition: order_001 resolved)
User: 升舱多少钱
Expected:
  route=unsupported_with_context
  No invented price
  Does not ask for order id again
```

## Case 10: Long debug command — not pure confirmation
```
User: [long pasted text containing words like 确认/pending_action/change_seat but also other content]
Expected:
  is_pure_confirmation=false
  route ≠ clarification with no-pending-action template
  No sensitive write
```

## Case 11: LLM parse error — safe response
```
(precondition: LLM returns malformed JSON)
Expected:
  User-facing answer does NOT contain raw JSON parse error
  parse_error_type set
  safe_error_response_applied=true
  write_action_executed=false
```
