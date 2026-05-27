# EvoToolAgent — Resume Bullets

## 中文版

**项目：EvoToolAgent：面向航空客服业务的受控 Tool-use Agent 后端系统**

- 基于 FastAPI 设计并实现航空客服 Tool-use Agent Runtime，支持订单查询、航班查询、退票、换座、升舱和航班知识问答等多轮业务场景，覆盖 6 类业务工具和离线 RAG 知识检索。
- 设计 Dialogue State Manager，维护 pending_action、pending_clarification、dialogue_focus 和 expired_pending_action 四种对话状态，实现弱确认消歧（"是的"仅在 focus 为 pending_confirmation 时执行）、RAG 插话保护（插话后 focus 变为 non_pending_interruption 阻止误执行）和危险操作二次确认。
- 构建安全工具调用机制，change_seat、cancel_order、execute_upgrade 等数据库写操作必须经过 pending confirmation 两段式确认，避免 LLM 直接执行危险写入。读写分离：查询类直接返回，状态变更类先创建 pending 再确认执行。
- 通过 set_pending_action_with_focus 原子设置 pending_action 和 dialogue_focus，消除创建和设置之间的竞态窗口，确保弱确认能可靠找到焦点状态。
- 接入 PostgreSQL 和 Redis，分别验证业务数据持久化和会话状态持久化。解决 PostgreSQL 外键约束导致的 seed 失败、Redis session 跨 eval case 污染、clear_pending_action 使用 pop 导致 KeyError 等工程问题。
- 实现 MCP stdio Server，对外暴露 airline_chat 受控入口和 4 个只读工具（get_order_info、get_flight_info、calculate_refund、search_flight_docs），避免外部 Agent 绕过安全状态机直接调用危险写工具。
- 建立 10 层确定性评测体系，覆盖核心业务（Smoke 17/17）、多轮状态（Session Context 12/12、Dialogue State 10/10）、RAG（Gated 12/12、Order-aware 10/10、Scale 29/30×2）、基础设施（PostgreSQL、Redis 5/5）、外部接口（MCP 15/15）、语义安全（Formal Eval 87/87）和动态模拟（Tau-style 20/20 pass^3）。
- 实现 Per-turn Trace 系统，每轮对话自动记录 normalized_input、route_decision、tool_calls、pending_action、dialogue_state 到独立 DB session，支持事后审计和 eval trace checker 安全检查。

## English Version

**Project: EvoToolAgent — Controlled Tool-use Agent Runtime for Airline Customer Service**

- Built a FastAPI-based controlled Tool-use Agent Runtime supporting order query, flight query, refund/cancel, seat change, cabin upgrade, and offline flight knowledge QA across multi-turn conversations with 6 business tools and RAG integration.
- Designed a Dialogue State Manager with pending_action, pending_clarification, dialogue_focus, and expired_pending_action to handle weak confirmation disambiguation (weak "yes" only executes when focus is pending_confirmation), RAG interruption safety (focus changes to non_pending_interruption after interruption), and mandatory pending confirmation for dangerous writes.
- Implemented a safety-first tool execution mechanism where change_seat, cancel_order, and execute_upgrade require two-phase pending confirmation — preventing LLM from directly invoking dangerous database writes. Read operations execute immediately; state-changing operations require explicit user confirmation.
- Created atomic set_pending_action_with_focus to eliminate race conditions between pending_action creation and dialogue_focus setting, ensuring reliable weak confirmation behavior.
- Verified PostgreSQL for business data persistence and Redis for session/dialogue-state persistence. Resolved PostgreSQL FK constraint seed failures, Redis session cross-case eval pollution, and KeyError from clear_pending_action using pop.
- Added a safe MCP stdio server exposing airline_chat (controlled Agent Runtime entrypoint) and 4 read-only tools while preventing direct exposure of dangerous write tools to external agents.
- Built a 10-layer deterministic eval suite covering core workflows (Smoke 17/17), multi-turn state (Session Context 12/12, Dialogue State 10/10), RAG (Gated 12/12, Order-aware 10/10, Scale 29/30×2), infrastructure (PostgreSQL, Redis 5/5), external interface (MCP 15/15), semantic safety (Formal Eval 87/87), and dynamic simulation (Tau-style 20/20 pass^3).
- Implemented per-turn trace logging with independent DB session, recording normalized_input, route_decision, tool_calls, pending_action lifecycle, and dialogue_state for post-hoc audit and eval trace checker safety verification.
