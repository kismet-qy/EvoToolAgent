# Final Demo Checklist — EvoToolAgent v3.8

## Prerequisites

```bash
python scripts/seed_db.py --reset
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 for the chat UI.

---

## Demo Flows

### 1. General Chat
**你好**
→ Greeting with capability introduction.

### 2. Order Query
**查一下 order_001**
→ Returns order_001 details: flight_no MU001, seat 12A, status active, cabin economy.

### 3. Refund Slot Filling (focus-matched action confirm)
```
退票
order001
退票
```
→ Turn1: asks for order_id. Turn2: creates cancel pending + shows refund amount. Turn3: executes cancel_order (focus-matched action confirmation).

### 4. Refund Explicit Confirm
```
退票
order001
确认
```
→ Turn1: asks for order_id. Turn2: creates cancel pending. Turn3: strong confirmation executes cancel_order.

### 5. Implicit Ticket
```
查一下 order_001
帮我把这个票退了
是的
```
→ Turn1: queries order. Turn2: creates cancel pending for the implicit ticket. Turn3: weak confirmation executes cancel.

### 6. Seat Weak Confirmation
```
帮我把 order_001 换到 14A
是的
```
→ Turn1: creates seat pending + asks confirmation. Turn2: weak confirmation executes change_seat (focus=pending_confirmation).

### 7. Seat RAG Interruption
```
帮我把 order_001 换到 14A
MU201 有餐食吗
是的
确认换座
```
→ Turn1: seat pending created. Turn2: RAG answer. Turn3: "是的" does NOT execute (weak confirm blocked by interruption). Turn4: "确认换座" executes change_seat.

### 8. Order-aware RAG
```
order_001 有餐食吗
order_001 行李能带多少
```
→ Both resolve order_001 → flight_no → RAG answer with source citation.

### 9. Query-Only Refund
```
order_001 退票能退多少钱
```
→ Returns refund amount only. No pending_action created. No cancel_order.

### 10. No Pending Confirmation
```
确认
```
→ Returns "当前没有待确认的操作，请先告诉我要办理的业务。"

### 11. MCP Flow (via MCP client)
```
airline_chat(session_id="mcp_demo", message="帮我把 order_001 换到 14A")
→ returns confirmation prompt, pending_action exists

airline_chat(session_id="mcp_demo", message="确认")
→ executes change_seat, write_action_executed=true
```

## Eval Quick Check

```bash
python scripts/run_eval_suite_summary.py
```

Expected: all 10 suites PASS.
