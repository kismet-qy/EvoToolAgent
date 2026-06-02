# Multi-User Order Isolation

Demo-level user-aware isolation without login/register/JWT/OAuth.

## Design

- `user_id` is passed via API request body, selectable via frontend user switcher.
- Runtime, order_resolver, and session store are all user-aware.
- Session key uses `{session_id}:{user_id}` composite — same session_id with different user_id does not share pending/dialogue_focus.
- `order_resolver` enforces `Order.user_id == current_user_id` on all resolution paths (P1–P6).
- Cross-user order query, write, and RAG access are all denied (returns "not found or not yours").

## Seed Data

| User | Orders | Purpose |
|------|--------|---------|
| `user_001` (Alice) | order_001 | Main test user |
| `user_002` (Bob) | order_101, order_102 | Isolation verification |

## Eval

```bash
python scripts/run_multi_user_eval.py
```

8 cases covering:
- Query isolation (user_002 queries own order, user_001 denied)
- Write isolation (user_002 cancels own order, user_001 denied)
- RAG isolation (user_002 order-aware RAG, user_001 denied)
- Session isolation (same session_id, different user_id — pending not shared)
- Slot-fill isolation

## Frontend

The frontend includes a user switcher (user_001 / user_002) for demo purposes.

## Known Limitations

- `user_id` is trusted demo input — no real auth/JWT/OAuth.
- No RBAC/admin system.
- No concurrency stress testing.
- Future: auth layer, token-based identity, permission model.
