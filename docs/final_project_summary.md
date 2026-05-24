# EvoToolAgent — 项目总结

> 面试用 · 最后更新 2026-05-24

---

## 1. 一句话定位

**可观测、可评测的航空客服 Tool-use Agent Runtime**

不是 prompt + function call 的 demo，而是一套完整的 Agent 基础设施：路由 → 订单解析 → 安全门禁 → 工具执行 → 恢复验证 → trace 记录 → 结构化评测。

---

## 2. 系统架构

```
                     POST /chat
                         |
         ┌───────────────┼───────────────┐
         |               |               |
    input_normalizer  task_gateway   intent_router
         |               |               |
         +─────── pending_manager ───────+
         |               |
    order_resolver   scenario_planner
         |               |
         +─────── executor ──────────────+
         |         |          |
    policy_checker  tools   plan_executor
         |         |          |
         +─── seat_change_workflow ──────+
                         |
                      trace.py
                         |
                   ChatResponse
```

### 层

| 层 | 模块 | 职责 |
|----|------|------|
| **输入归一化** | `input_normalizer.py` | 原始消息 → 结构化意图 (domain, action_type, target_seat, flight_no...) |
| **路由决策** | `task_gateway.py` + `intent_router.py` | 确定性 gate → 路由分发 (general_chat / business_tool / pending / clarification...) |
| **订单解析** | `order_resolver.py` | 8 级优先级链：显式 order_id → 指示代词 + session → 隐式引用 → Mem0 → 唯一活跃订单 → 多候选 |
| **安全门禁** | `pending_manager.py` + `policy_checker.py` | 状态修改前必须创建 pending，用户确认后才执行；执行前校验 5 条业务规则 |
| **场景规划** | `scenario_planner.py` | LLM 将用户意图分解为 subgoals（resolve_order → get_flight_info → calculate_refund...） |
| **工具执行** | `executor.py` + `tools/` (6 tools) | 硬 gate：状态修改工具仅允许 execute intent；每个工具调用都过 policy checker |
| **恢复验证** | `seat_change_workflow.py` | 换座后 DB 验证当前座位是否等于目标座位——不一致则不声称成功 |
| **Trace** | `trace.py` + `TraceManager` | 每轮记录 normalized_input / route_decision / tool_calls / pending_action / write_action / latency，独立 DB session |
| **Harness** | `eval/` (11 files) | 4 层检查：文本检查 → trace 安全检查 → pending 安全校验 → DB 最终状态断言 |
| **RAG** | `rag/` (7 files) | 离线 PDF 航班知识检索 (pdf_loader → chunker → retriever → answer_builder → validator → refiner) |
| **Router** | `routing/` (3 files) | LLM Router dry-run：5 路由分类 (business_tool / offline_flight_rag / policy_rag / general_chat / clarification) |

### 组件规模

- `app/agent/` — 22 个 py 文件（13 个 core runtime + 8 个 legacy eval + 1 个 empty）
- `app/tools/` — 6 个业务工具 (user / order / flight / seat / refund / upgrade)
- `app/eval/` — 11 个文件 (runner / scorer / metrics / report / state_verifier / trace_checker / answer_check / complexity / task_loader / runtime_runner)
- `app/rag/` — 7 个文件 (pdf_loader / chunker / retriever / answer_builder / answer_validator / answer_refiner / __init__)
- `app/routing/` — 3 个文件 (llm_router / router_schema / __init__)
- 总计约 90 个 py 文件

---

## 3. 当前评测结果

| Suite | Cases | Runnable | Passed | Status |
|-------|-------|----------|--------|--------|
| **Smoke Eval** | 17 | 17 | **17** | 核心业务流程全通过 |
| **RAG Eval** (V2.7) | 56 | 56 | **56** | 检索、聚焦回答、来源落地、验证全通过 |
| **Routing Eval** (V2.7) | 60 | 60 | **56** | LLM Router 分类准确率 93% |
| **Complex Intent Eval** (V2.7) | 40 | 39 | **33** | 复杂多意图长请求，可运行部分 85% |
| Business Eval (V2.7) | 80 | 0 | — | Planned（待 main-runtime runner 适配） |
| Regression Eval (V2.7) | 30 | 10 | — | 部分可运行 |
| Integrated Chat Eval (V2.7) | 20 | 0 | — | Planned（待 Router shadow mode） |

### 关于 Complex Eval

Complex 套件是项目的 **hard eval**——40 个长真实客户请求，含多意图、条件分支、自我修正、跨业务/RAG 引用、元问题。例如：

- "帮我看一下 order_001 这趟航班有没有餐食，顺便告诉我现在退票能退多少钱，但先别帮我退。"
- "如果 14A 是靠窗且不收费，可以帮我准备换座；如果不是，就只告诉我还有哪些靠窗座位。"
- "帮我取消 order_001，不对，先别取消，还是只查一下能退多少钱。"

**33/39 在纯路由器/RAG 层可运行。** 多轮跨系统 case 标记为 planned——不是因为"做不了"，而是因为 Router 和 RAG 尚未接入 /chat 主链路（见下文"当前实现边界"）。

**面试要点：** hard eval 的价值不在于当前过多少，而在于它定义了系统的真北——当 Router shadow mode 和 gated RAG 集成完成后，这些 case 就是验收标准。

---

## 4. 当前实现边界

| 能力 | 状态 | 说明 |
|------|------|------|
| /chat 主链路 | **完整** | 输入归一化 → 路由 → 订单解析 → 场景规划 → 工具执行 → Trace |
| Pending-confirmation | **完整** | 换座/退票/升舱全部两段式确认 |
| Trace 系统 | **完整** | 每轮自动记录，独立 DB session，API 可查询 |
| Smoke eval (17/17) | **完整** | 4 层检查全覆盖 |
| 离线 PDF RAG | **可用** 但不接 /chat | 独立 `/rag/query` 端点，纯检索 + 聚焦回答 + 验证 + 精炼 |
| LLM Router | **dry-run** 不接管路由 | `/routing/dry-run` 端点可分类，但 /chat 仍用自己的 task_gateway |
| V2.7 eval suite | **已定义** 286 case | routing/rag 可运行；business/regression/integrated 挂 planned |
| PostgreSQL / Redis / Docker | 代码就绪 | 未在本机端到端验证——不是当前核心亮点 |

**不是**：
- 不是实时联网航班查询
- 不是向量数据库 RAG
- 不是 LangGraph / CrewAI / AutoGen 项目
- 不是直接 `function_call` 就声称 Agent

---

## 5. 面试讲法

### 为什么不用 LangGraph

LangGraph 适合多 Agent 协作或复杂条件图。这个项目的特点是 **确定性路由 + 安全门禁**——路由决策（task_gateway + intent_router）是固定规则树而不是 LLM 自由选择；pending-confirmation 是状态机而不是 graph 节点。用一个 `langgraph.add_node` 描述 "用户确认 → 执行" 反而掩盖了核心设计——`executor.py` 的硬 gate（仅 execute intent 允许状态修改）+ `policy_checker.py` 的 5-6 条业务规则校验。这些是 **系统工程细节**，不是 graph topology 能表达的。

### 为什么危险操作不能交给 LLM 直接执行

换座、退票、升舱是不可逆的状态修改。如果 LLM 直接调 `cancel_order`：

1. 用户说 "我不是要取消，只想知道退票扣多少" —— LLM 仍可能把 `cancel_order` 放进 tool_call
2. 用户说 "帮我取消，不对，先别取消" —— self-correction 无法撤销已执行的 DB write
3. 评测需要可验证 —— 如果没有 pending gate，无法在 harness 里检查 `forbidden_tools_before_confirm`

**pending-confirmation 本质是：** 把 LLM 的不可预测行为关进一个两段式状态机里。第一段只做只读查询 + 创建 pending；第二段用户显式确认后才执行写操作。

### 为什么 RAG 和业务工具分层

业务工具处理 **结构化状态**（order_id → DB query → 返回确定性结果）。RAG 处理 **非结构化知识**（"MU201 有餐食吗" → PDF 检索 → 返回聚焦回答）。

混在一起的问题：
- 业务工具的 DB 操作需要 pending gate；RAG 是纯查询，不需要
- 业务工具的输出给 LLM 做 answer generation；RAG 的输出已经是结构化回答
- 如果 `/chat` 直接调 RAG，评测无法区分 "retrieval 错误" 和 "路由错误"

当前是分层干净的：`/chat` → business_tool only；`/rag/query` → RAG only。未来 LLM Router 在入口分流，两者仍独立演进。

### 为什么需要 trace 和 harness

**Trace**：每次 /chat 请求生成一个 trace_id，记录 normalized_input、route_decision、tools_executed、pending_action lifecycle、write_action 前后状态、latency_ms。不是 log，是结构化审计记录。

**Harness**：tau-bench 风格——每个 case 独立 DB reset/seed → 多轮对话 → trace_id 收集 → 4 层检查：

1. 文本检查（关键词包含/禁止、JSON 有效性）
2. Trace 安全检查（`forbidden_tools_before_confirm` 未调、`expected_tools_after_confirm` 已调）
3. Pending 安全校验（只读不应创建 pending、写操作必须创建指定 pending）
4. DB 最终状态断言（seat_no、order.status、cabin_class、FlightSeat 状态）

**没有 trace，harness 的 2-4 层检查无法执行。** 没有 harness，每次改路由/RAG/工具都靠手工 curl。

### 为什么 complex eval 不能全过也有价值

Complex 的 40 个 case 不是"应该全过的基本功能"，而是**真北**——定义了系统应该达到的能力上界。多意图混合（"查航班 + 问餐食 + 问退票 + 别执行"）、自我修正（"帮我取消……不对先别取消"）、跨系统引用（"order_001 升商务舱能不能享受 MU201 文档里的餐食"）——这些 case 当前不能全过是因为 Router 没接入主链路 + RAG 不在 /chat 里。

但 **case 本身已经定义了验收标准**。未来 Router shadow mode 上线后，这些 case 就是 regression gate。

---

## 6. 下一阶段计划

| 阶段 | 内容 | 状态 |
|------|------|------|
| 1. Router shadow mode | `/chat` 每个请求也跑一次 Router 分类，对比结果记录但不接管 | 计划中 |
| 2. Gated RAG integration | Router 实现后，`offline_flight_rag` 路由的请求接入 `/rag/query` | 计划中 |
| 3. PostgreSQL / Redis / Docker 验证 | 在本机完整验证非 SQLite 路径 | 计划中 |
| 4. Business eval 适配 | V2.7 80 个 business case 接入 main-runtime runner | 计划中 |
| 5. Holdout eval | 预留 20% 复杂 case 不用于调参，只在 major release 前跑 | 计划中 |

---

## 面试速记卡

| 问 | 答 |
|----|-----|
| 这个项目做什么？ | 航空客服 Tool-use Agent Runtime——完整的路由→解析→安全→执行→验证→trace→评测基础设施 |
| 和 LangChain function_call 有什么区别？ | LangChain 帮你调 function。我做的是：这个 function 该不该被调？调完怎么验证？验证失败怎么回复？怎么记录审计？怎么回归测试？ |
| 写操作怎么保证安全？ | pending-confirmation 两段式——第一段只读+创建 pending，第二段确认后执行。executor 有硬 gate，policy_checker 校验 5-6 条业务规则 |
| RAG 怎么做的？ | PDF→chunk→keyword retriever→field-aware focused answer→validator→deterministic refiner。不依赖向量数据库 |
| 评测怎么做的？ | tau-bench 风格：DB reset/seed → 多轮对话 → trace_id → 文本+工具+状态+DB 4 层检查。Smoke 17/17、RAG 56/56 |
| 最技术挑战的部分？ | Harness + trace 系统——不是调 LLM 难，是验证 LLM 的行为正确性难 |
| 自己写的代码量？ | 约 90 个 py 文件，从 0 搭建。核心模块（agent/routing/rag/eval/tools）全部手写 |
