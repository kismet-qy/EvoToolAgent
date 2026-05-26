# Dialogue State Manager (V3.3)

## Overview

The Dialogue State Manager adds three lightweight tracking layers on top of the existing
session state, making multi-turn conversations more natural without breaking existing flows.

## Three State Layers

### 1. `pending_action` — Waiting for confirmation of dangerous operations

Already existed. Tracks seat change, cancel order, and upgrade operations that require
explicit user confirmation before execution.

### 2. `pending_clarification` — Slot filling for missing fields

When the system asks the user for a missing field (e.g. "请提供订单号"), it stores the
context so the user's next message can continue the workflow instead of starting fresh.

```
User: 退票
System: 请提供订单号
  → session["pending_clarification"] = {
      "workflow": "refund_cancel",
      "missing_field": "order_id",
      "original_message": "退票"
    }

User: order001
  → Detected as filling missing order_id
  → Continues refund_cancel with order_001
  → Calculates refund, creates cancel_order pending
  → Asks for confirmation
```

### 3. `dialogue_focus` — What the next short reply refers to

After each response, the system infers what the user's next likely short reply refers to:

- `pending_confirmation`: Assistant just asked "是否确认换座/退票/升舱?"
- `slot_filling`: Assistant just asked for missing field
- `rag_clarification`: Assistant just provided RAG flight knowledge
- `none`: No clear focus

## Strong vs Weak Confirmation

| Strength | Examples | Can execute pending? |
|----------|----------|---------------------|
| **Strong** | 确认, 确认换座, 确认退票, 确认取消 | Yes, always |
| **Weak** | 是的, 对, 可以, 好的, 嗯 | Only if `dialogue_focus.type == "pending_confirmation"` |

### Why this matters

Without weak confirmation disambiguation:

```
User: 帮我把 order_001 换到 14A
System: 请确认是否换座... (focus=pending_confirmation)
User: MU201 有餐食吗
System: [RAG answer about MU201] (focus=rag_clarification)
User: 是的
→ OLD: Executes seat change (wrong!)
→ NEW: Answers RAG continuation (correct)
```

With weak confirmation disambiguation:
- "是的" with `focus.type == "rag_clarification"` → continues RAG, does NOT execute pending
- "是的" with `focus.type == "pending_confirmation"` → executes pending
- "是的" with no focus → asks user to clarify

## Examples

### Slot filling: 退票 → order001 → 确认

```
Turn 1: 退票
  → Asks for order_id, stores pending_clarification (workflow=refund_cancel)

Turn 2: order001
  → Detects slot-fill, continues refund_cancel for order_001
  → Calculates refund, creates cancel_order pending
  → Asks confirmation

Turn 3: 确认
  → Strong confirmation, valid pending → executes cancel_order
```

### Weak confirmation after RAG

```
Turn 1: 帮我把 order_001 换到 14A
  → Creates seat change pending, focus=pending_confirmation

Turn 2: MU201 有餐食吗
  → RAG answer about MU201 meals, focus=rag_clarification

Turn 3: 是的
  → Weak confirmation, focus=rag_clarification → continues RAG, does NOT execute seat change
  → Pending preserved for later explicit confirmation
```

### Strong confirmation

```
Turn 1: 帮我把 order_001 换到 14A
  → Pending created

Turn 2: 确认
  → Strong confirmation → executes immediately
```

## Safety Guarantees

- Weak confirmation ("是的/对/可以") NEVER executes dangerous writes without `pending_confirmation` focus
- Slot filling requires explicit order_id; invalid orders do not fallback to session context
- Dialogue focus is advisory only — does not override explicit user intent
- All existing strong confirmation flows preserved

## Trace

`_dialogue_state` trace step records:
- `pending_clarification`: current slot-filling state
- `dialogue_focus`: current focus type
- `confirmation_strength`: strong/weak/none
- `focus_used_for_routing`: whether focus influenced routing
- `decision`: which action was taken
