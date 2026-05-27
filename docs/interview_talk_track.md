# EvoToolAgent — Interview Talk Track

## 30-Second Pitch

EvoToolAgent is a controlled Tool-use Agent Runtime for airline customer service. It handles order queries, refunds, seat changes, cabin upgrades, and flight knowledge questions across multi-turn conversations. Unlike a simple LLM wrapper, it enforces safety through pending confirmation, dialogue state tracking, and deterministic workflows. Dangerous write operations never execute directly from LLM output. The system includes PostgreSQL, Redis, MCP integration, and a 10-suite deterministic eval framework.

## 2-Minute Architecture

The system runs on FastAPI, accepting requests through `/chat` or via MCP's `airline_chat` tool. Each request flows through: input normalization → strong confirmation gate → slot-filling → dialogue state check → intent routing → workflow dispatch. Business tools (order, flight, seat, refund, upgrade) operate through SQLAlchemy async with PostgreSQL or SQLite. Offline flight knowledge RAG uses metadata_keyword and BM25 retrieval. Session state (pending_action, dialogue_focus) persists through MemoryStore or Redis. Per-turn traces are written to an independent DB session. A 10-suite deterministic eval framework validates every layer.

## 5-Minute Deep Dive

### Request Flow for "帮我把 order_001 换到 14A"

1. Session loaded from Redis/Memory → normalization extracts action_type=seat_change, target_seat=14A
2. Strong confirmation gate: not triggered (no "确认" keyword)
3. Dialogue state: no existing focus
4. Router: action_prepare/seat → dispatches to seat_change_workflow
5. Workflow: get_order_info → get_seat_map → seat 14A available → create pending_action
6. `set_pending_action_with_focus` atomically sets pending_action AND dialogue_focus=pending_confirmation
7. Answer: "已将找到座位14A，请确认是否换座"

### Why pending_action and dialogue_focus Are Separated

`pending_action` tracks WHAT operation needs confirmation. `dialogue_focus` tracks WHAT the last assistant response was about. They can diverge: after a RAG interruption, pending_action still exists (seat change pending), but dialogue_focus becomes non_pending_interruption. This prevents "是的" from accidentally executing the old pending.

### Weak Confirmation Safety

Weak confirmation ("是的", "对", "可以") only executes when dialogue_focus.type is "pending_confirmation". After a RAG/general_chat turn, focus changes to "non_pending_interruption", blocking weak confirmation. The user must say "确认换座" (strong confirmation) to execute.

### Redis: What It Adds and What Broke

Redis stores session state across process restarts. During development, we found that Redis session keys from previous eval runs polluted subsequent tests. We added `clear_eval_sessions()` that scans for known eval prefixes and deletes them before each suite runs.

### PostgreSQL: What It Exposed

SQLite doesn't enforce foreign keys by default. PostgreSQL does. Our seed data had orders referencing passenger_001 without creating the passenger row first. PostgreSQL rejected the insert. We fixed seed insertion order (users → passengers → flights → orders) and added `reset_database` deletion order (child tables before parent tables).

### MCP: Why Dangerous Write Tools Are Not Exposed

If we exposed `change_seat` directly as an MCP tool, an external agent could bypass the entire safety mechanism: no pending confirmation, no dialogue focus tracking, no expiration, no trace. Instead, we expose `airline_chat` which routes through the full Agent Runtime — preserving all safety guarantees.

### Eval Design Philosophy

We don't use LLM-as-judge. Every check is deterministic: route classification, tool calls, write_action_executed, pending_action state, DB state assertions. Formal Eval tests 87 fixed semantic variants. Tau-style Eval runs 20 tasks × 3 trials with a rule-based user simulator and policy checks. This is tau-bench-inspired, not official tau-bench.

## Interview Q&A

**这个项目和普通 workflow 有什么区别？**
普通 workflow 是固定规则：A→B→C。我们的 Agent 需要理解用户多变的自然语言输入（"退票", "帮我把这个票退了", "这票不坐了帮我退掉"），在运行时动态路由到正确的 workflow，同时跟踪多轮对话状态。

**这个项目为什么算 Agent？**
因为它具备：环境感知（session、DB、RAG）、自主决策（路由、focus 管理）、工具使用（6 类业务工具 + RAG）、多轮记忆（dialogue state）、安全约束（pending confirmation）。

**为什么不能让 LLM 直接调用 cancel_order？**
LLM 可能在用户说"退票能退多少钱"时误调用取消，或者在 RAG 问答后误把"是的"当成退票确认。我们的系统通过 pending confirmation 和 dialogue_focus 双重门控防止这类误操作。

**为什么长期记忆不能替代 dialogue state？**
Mem0 等长期记忆是模糊的、语义的，适合"上次聊过什么"。但 dialogue_focus 需要精确到"上一轮助理是否在问确认换座"——这需要确定性状态机，不能靠 embedding 相似度。

**RAG 插话后为什么不能让"是的"执行旧 pending？**
因为用户说"是的"更可能是在回应刚才的 RAG 回答（"MU201 有餐食吗？是的"），而不是在确认 3 轮前的换座请求。dialogue_focus 记录了这一点。

**Redis 接入后遇到了什么问题？**
Eval session 污染：上一个 eval 的 pending_action 留在 Redis，导致下一个 case 误以为有待确认操作。我们通过 `clear_eval_sessions` + eval 前缀扫描解决。

**PostgreSQL 接入后暴露了什么问题？**
FK 约束：seed 数据中 orders 引用了不存在的 passenger_001。SQLite 静默允许，PostgreSQL 拒绝。以及 `session.pop("pending_action")` 导致 `_session_summary` KeyError。

**MCP 接入有什么价值？**
让外部 Agent（Claude Desktop、Cursor）可以把 EvoToolAgent 当作工具调用。`airline_chat` 保留了完整的 pending confirmation 安全链路。

**你的 eval 为什么有说服力？**
10 层 eval、无 LLM judge、全部确定性检查。从 smoke（17 条）到 Formal（87 条）到 Tau-style（60 次对话），每层覆盖不同维度的安全性和功能正确性。

**Formal Eval 和 Tau-style Eval 有什么区别？**
Formal Eval 测试固定话术变体（"退票" vs "我要退票" vs "帮我取消"），检查路由、工具、DB 状态。Tau-style Eval 模拟真实用户（规则驱动），测试动态多轮对话、policy 违规、pass^k 一致性。

**这个项目还有哪些不足？**
语料覆盖有限（口语化表达如"不坐了"未完全支持），RAG 是离线模拟数据，无认证/权限层，未接入官方 tau-bench。这些是已知边界，非设计缺陷。
