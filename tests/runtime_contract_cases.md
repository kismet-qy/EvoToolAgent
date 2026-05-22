# Runtime Contract Regression Cases V2.0.4

## Case 1: Normal order query
```
User: 我那张票是从哪飞到哪的
Expected: is_pure_confirmation=false, route=simple_rule, workflow=order_flight,
          session_last_order_id=order_001, no no-pending-action template
```

## Case 2: Normalized order ID
```
User: order001 的状态是什么
Expected: normalized_order_id=order_001, route=simple_rule
```

## Case 3: Current seat query
```
User: 我的座位在哪
Expected: route=simple_rule, shows current seat, no pending_action
```

## Case 4: Ambiguous seat reference
```
User: 换12吧
Expected: ambiguous_seat_reference=true, route=clarification,
          no pending_action, no change_seat
```

## Case 5: Explicit seat change → action_prepare
```
User: 换12c
Expected: target_seat=12C, route=action_prepare,
          pending_action change_seat(order_001, 12C),
          write_action_executed=false, answer asks confirmation
```

## Case 6: Confirm pending → execute
```
(pre: pending_action exists for 12C)
User: 确认
Expected: route=pending_action, tools_executed includes change_seat,
          post_write_verification_passed=true, write_action_executed=true,
          pending_action cleared
```

## Case 7: Verify seat persisted
```
(pre: Case 6 succeeded)
User: 我的座位现在在哪
Expected: current seat=12C from DB, route=simple_rule
```

## Case 8: Fresh session confirm
```
User: 确认
Expected: route=clarification, reason=confirmation_without_pending_action,
          write_action_executed=false
```

## Case 9: Seat fee inquiry
```
User: 换11A要花钱吗
Expected: seat_fee_inquiry=true, route=knowledge_policy,
          pending_action empty, change_seat not executed
```

## Case 10: Unsupported capability
```
User: 升舱多少钱
Expected: route=unsupported_with_context, no invented price
```

## Case 11: Long pasted text with confirm words
```
User: [long debug command containing 确认/pending_action/change_seat]
Expected: is_pure_confirmation=false, no sensitive write
```
