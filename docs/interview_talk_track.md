# EvoToolAgent — 面试话术

## 30 秒电梯演讲

EvoToolAgent 是一个面向航空客服的受控 Tool-use Agent 运行时系统。它能在多轮对话中处理订单查询、退票、换座、升舱和航班知识问答。和简单的 LLM 包装不同，它通过 pending confirmation、对话状态跟踪和确定性工作流来保障安全——危险写操作永远不会从 LLM 输出直接执行。系统包含 PostgreSQL、Redis、MCP 集成，以及 10 层确定性评测框架。

## 2 分钟架构说明

系统运行在 FastAPI 上，通过 `/chat` 或 MCP 的 `airline_chat` 工具接收请求。每个请求经过：输入归一化 → 强确认门控 → 槽位填充 → 对话状态检查 → 意图路由 → 工作流调度。业务工具（订单、航班、座位、退款、升舱）通过 SQLAlchemy async 操作 PostgreSQL 或 SQLite。离线航班知识 RAG 使用 metadata_keyword 和 BM25 检索。会话状态（pending_action、dialogue_focus）通过 MemoryStore 或 Redis 持久化。每轮对话的 Trace 写入独立 DB 会话。10 层确定性评测框架验证每一层。

## 5 分钟深潜

### "帮我把 order_001 换到 14A"的请求流程

1. 从 Redis/Memory 加载会话 → 归一化提取 action_type=seat_change, target_seat=14A
2. 强确认门控：未触发（没有"确认"关键词）
3. 对话状态：无现有 focus
4. 路由器：action_prepare/seat → 调度到 seat_change_workflow
5. 工作流：get_order_info → get_seat_map → 座位 14A 可用 → 创建 pending_action
6. `set_pending_action_with_focus` 原子地设置 pending_action 和 dialogue_focus=pending_confirmation
7. 回答："已找到座位14A，请确认是否换座"

### 为什么 pending_action 和 dialogue_focus 是分开的

`pending_action` 跟踪**什么操作**需要确认。`dialogue_focus` 跟踪上一条助理回复**关于什么**。它们可以不同：RAG 插话后，pending_action 仍然存在（换座待确认），但 dialogue_focus 变成了 non_pending_interruption。这防止"是的"意外执行旧的 pending。

### 弱确认安全

弱确认（"是的"、"对"、"可以"）仅在 dialogue_focus.type 为 "pending_confirmation" 时执行。RAG/通用聊天轮次后，focus 变为 "non_pending_interruption"，阻止弱确认。用户必须说"确认换座"（强确认）才能执行。

### Redis：加了什么，坏了什么

Redis 跨进程重启存储会话状态。开发过程中发现：之前 eval 运行的 Redis session key 污染了后续测试。我们加了 `clear_eval_sessions()`，在每套 eval 运行前扫描已知 eval 前缀并删除。

### PostgreSQL：暴露了什么问题

SQLite 默认不强制外键。PostgreSQL 强制。我们的 seed 数据在创建 passenger_001 之前就在 orders 中引用了它。PostgreSQL 拒绝插入。我们修复了 seed 插入顺序（users → passengers → flights → orders），并修正了 reset_database 的删除顺序（子表先于父表）。

### MCP：为什么不暴露危险写工具

如果直接暴露 `change_seat` 作为 MCP 工具，外部 agent 可以绕过整个安全机制：没有 pending confirmation、没有 dialogue focus 跟踪、没有过期处理、没有 trace。所以我们暴露 `airline_chat`，它通过完整的 Agent Runtime 路由——保留所有安全保障。

### 评测设计哲学

我们不用 LLM 做裁判。每个检查都是确定性的：路由分类、工具调用、write_action_executed、pending_action 状态、DB 状态断言。Formal Eval 测试 87 个固定语义变体。Tau-style Eval 用基于规则的用户模拟器运行 20 个任务 × 3 次试验，进行 policy 检查和 pass^k 一致性验证。这是 tau-bench 风格评测，非官方 tau-bench。

## 面试问答

**这个项目和普通 workflow 有什么区别？**
普通 workflow 是固定规则：A→B→C。我们的 Agent 需要理解用户多变的自然语言输入（"退票"、"帮我把这个票退了"、"这票不坐了帮我退掉"），在运行时动态路由到正确的 workflow，同时跟踪多轮对话状态。

**这个项目为什么算 Agent？**
因为它具备：环境感知（session、DB、RAG）、自主决策（路由、focus 管理）、工具使用（6 类业务工具 + RAG）、多轮记忆（dialogue state）、安全约束（pending confirmation）。

**为什么不能让 LLM 直接调用 cancel_order？**
LLM 可能在用户说"退票能退多少钱"时误调用取消，或者在 RAG 问答后误把"是的"当成退票确认。我们的系统通过 pending confirmation 和 dialogue_focus 双重门控防止这类误操作。

**为什么需要 pending_action？**
它是危险操作的"待执行凭证"。没有它，系统无法区分"用户只是问问"和"用户真的要执行"。pending_action 有过期机制，防止遗留确认被误触发。

**为什么需要 dialogue_focus？**
因为对话焦点决定了弱确认的语义。"是的"在换座确认提示后是确认，在 RAG 回答后是对 RAG 的回应。没有 dialogue_focus，弱确认就是歧义的。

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
