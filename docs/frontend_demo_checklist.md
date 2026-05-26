# Frontend Demo Acceptance Checklist — v3.3-dialogue-state-stable

## Basic Chat

- [ ] **你好** — Returns greeting with capability introduction.
- [ ] **查一下 order_001** — Returns order details (flight_no, seat, status).
- [ ] **查一下 MU001** — Returns flight info (departure, arrival, gate).

## Refund Slot Filling

- [ ] **退票 → order001 → 退票** — Turn1 asks for order_id. Turn2 creates cancel pending. Turn3 executes cancel_order (focus-matched action confirmation).
- [ ] **退票 → order001 → 确认** — Turn1 asks for order_id. Turn2 creates cancel pending. Turn3 strong confirmation executes cancel_order.

## Implicit Ticket Reference

- [ ] **查一下 order_001 → 帮我把这个票退了 → 是的** — Turn1 queries order. Turn2 creates cancel pending for the implicit ticket. Turn3 weak confirmation executes cancel.

## Seat Change

- [ ] **帮我把 order_001 换到 14A → 是的** — Turn1 creates seat pending + asks confirmation. Turn2 weak confirmation executes change_seat.
- [ ] **帮我把 order_001 换到 14A → 确认** — Turn1 creates seat pending + asks confirmation. Turn2 strong confirmation executes change_seat.

## Seat Pending with RAG Interruption

- [ ] **帮我把 order_001 换到 14A → MU201 有餐食吗 → 是的 → 确认换座** — Turn1 creates seat pending. Turn2 answers RAG (focus changes to non_pending_interruption). Turn3 "是的" does NOT execute. Turn4 "确认换座" executes change_seat.

## Order-aware RAG

- [ ] **order_001 有餐食吗** — Resolves order_001 → flight_no → RAG answer with source citation.
- [ ] **order_001 行李能带多少** — Same resolution chain, returns baggage policy.

## Refund Query-Only

- [ ] **order_001 退票能退多少钱** — Returns refund amount only, no pending_action created.
- [ ] **我不是要取消，只想知道扣多少钱** — Same, query-only, no pending.

## Edge Cases

- [ ] **确认** (with no pending) — Returns "当前没有待确认的操作".
- [ ] **退票 → order999** — Returns "未找到订单 order_999，请核对订单号。" No fallback.
- [ ] **是的** (alone, no context) — Returns clarification asking what to confirm.
