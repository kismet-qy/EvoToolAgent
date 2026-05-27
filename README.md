# EvoToolAgent

**面向航空客服业务的受控 Tool-use Agent 后端系统**

基于 FastAPI 的航空客服 Agent Runtime，支持多轮对话状态管理、安全工具执行、离线 RAG、PostgreSQL、Redis 会话持久化、MCP 集成、Trace 日志和分层确定性评测。

## 解决什么问题

真正的客服系统不能只是回答问题。它需要查询订单、计算退款、换座、取消订单、升舱、回答航班知识问题。但 LLM 不能直接安全地执行数据库写操作——它可能把"退票能退多少钱"误解为取消请求，或者在 RAG 回答后把"是的"当成换座确认。

EvoToolAgent 通过 **pending confirmation（待确认操作）**、**dialogue state tracking（对话状态跟踪）** 和 **deterministic workflows（确定性工作流）** 来解决这个问题。危险写操作永远不会直接从原始用户意图执行。每个状态变更都必须通过显式确认门控。

## 核心功能

- 通用聊天、订单查询、航班查询
- 换座（需确认）
- 退票咨询（只读，不创建 pending）
- 退票/取消（需确认）
- 升舱（需确认）
- 直接航班 RAG（航班号 + 知识查询）
- 订单感知 RAG（订单号 → 航班号 → RAG）
- 对话状态管理器（pending_action、dialogue_focus、pending_clarification、expired_pending_action）
- Trace 日志（每轮记录 normalized_input、route、tools、pending 生命周期）
- PostgreSQL 验证模式
- Redis 会话存储（带 TTL）
- MCP 安全工具接口
- 10 层确定性评测框架

## 架构

```
前端 / MCP 客户端
  ↓
FastAPI /chat 或 MCP airline_chat
  ↓
Agent Runtime
  ├── 输入归一化
  ├── 强确认优先级门控
  ├── 槽位填充（pending_clarification）
  ├── 对话状态管理器
  ├── 意图路由 / RAG 门控
  └── 工作流调度
        ├── 业务工具（order, flight, seat, refund, upgrade）
        └── RAG 检索器（metadata_keyword / BM25）
              ↓
PostgreSQL / SQLite  +  Redis / Memory Session  +  Trace DB
              ↓
评测框架（10 层，确定性检查）
```

架构图见 [docs/architecture.md](docs/architecture.md)。

## 对话状态管理器

| 状态 | 用途 |
|---|---|
| `pending_action` | 等待确认的危险操作。包含 `created_user_turn` 和 `expires_after_user_turns`。 |
| `pending_clarification` | 系统需要补充信息时的槽位填充（如退票需要订单号）。 |
| `dialogue_focus` | 上一条助理回复关注的话题：`pending_confirmation`、`non_pending_interruption`、`rag_answered`、`slot_filling`。 |
| `expired_pending_action` | 最近过期的 pending，由强确认消费后返回显式"已过期"消息。 |

### 确认类型

**强确认**（始终执行有效 pending）：
确认 / 确认退票 / 确认换座 / 确认升舱 / 确认取消 / 执行吧

**弱确认**（仅在 dialogue_focus == pending_confirmation 时执行）：
是的 / 是 / 对 / 可以 / 好的 / 嗯

**焦点匹配动作确认**（动作词匹配 pending 工作流）：
退票（当 refund 焦点）、换座（当 seat 焦点）、升舱（当 upgrade 焦点）

### 关键规则

- 强确认在 handle_message 最前面运行——先于槽位填充、RAG、task gateway。
- 弱确认仅在 dialogue_focus.type == "pending_confirmation" 时执行。
- RAG/通用聊天插话后，dialogue_focus 变为 "non_pending_interruption"——弱确认被阻止。
- 危险写操作永远不会直接执行。始终需要 pending confirmation。

## 安全设计

- `change_seat`、`cancel_order`、`execute_upgrade` 需要 pending confirmation——从不从 LLM 输出直接调用。
- 只读退票咨询（"退票能退多少钱"）不创建 pending_action。
- 无效订单号（"order_999"）不回退到其他订单。
- RAG 路径只读——从不执行业务工具或修改数据库。
- MCP 不直接暴露危险写工具——必须通过 `airline_chat`。
- 过期 pending 返回显式"已过期"消息。

## RAG 设计

两种门控 RAG 集成模式：

| 模式 | 触发条件 | 机制 |
|---|---|---|
| 直接航班 RAG | 用户提供显式 flight_no | RAG 门控检查安全条件 → 查询离线知识 |
| 订单感知 RAG | 用户提供 order_id | 解析订单 → flight_no → RAG 门控 → 航班号前缀查询 |

200 条合成航班知识语料。两种检索器后端：`metadata_keyword`（默认）和 `bm25`（本地，无外部依赖）。

## 基础设施

| 组件 | 默认 | 可选 |
|---|---|---|
| 数据库 | SQLite | PostgreSQL（已验证） |
| 会话存储 | Memory | Redis + TTL（已验证） |
| MCP 服务器 | stdio | — |

可选配置见 `.env.postgres.example` 和 `.env.redis.example`。

### SSE Agent Event Streaming（v3.9）

新增 `POST /chat/stream` SSE 端点，流式推送 Agent 运行时事件（非 token 级 LLM 流式）。

事件类型：`start` → `routing` → `pending`（如存在）→ `tools` → `final` → `done`

```bash
# curl 示例
curl -N -X POST http://127.0.0.1:8000/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo","message":"帮我把 order_001 换到 14A"}'

# 检查脚本
python scripts/check_chat_stream.py
```

现有的同步 `POST /chat` 保持不变。详见 [docs/streaming_v3_9.md](docs/streaming_v3_9.md)。

### Skill Registry + EvalTriageSubAgent（v4.0）

零运行时元数据层。6 个 Skill Spec（退票/换座/升舱/RAG/安全确认/MCP 接口），结构化记录工具白名单、危险工具、确认规则、安全约束和 eval 链接。EvalTriageSubAgent 用确定性规则自动分类评测失败。

```bash
python scripts/check_skill_registry.py       # 校验 skill 元数据
python scripts/run_eval_triage_agent.py       # 自动分类 eval 失败
```

详见 [docs/skill_registry_v4_0.md](docs/skill_registry_v4_0.md)、[docs/subagents_v4_0.md](docs/subagents_v4_0.md)、[docs/future_skill_runtime_plan.md](docs/future_skill_runtime_plan.md)。

## 评测结果

| 评测套件 | 结果 |
|---|---|
| Smoke Eval | **17/17** |
| Dialogue State Eval | **10/10** |
| Session Context Eval | **12/12** |
| Gated RAG Chat Eval | **12/12** |
| Order-aware RAG Eval | **10/10** |
| RAG Scale Eval | meta 29/30; bm25 29/30 |
| Redis Session Eval | **5/5** |
| MCP Tools Eval | **15/15** |
| Formal Eval V3.7 | **87/87** |
| Tau-style Eval V3.8 | tasks **20/20** pass^3; trials **60/60** |

```bash
python scripts/run_eval_suite_summary.py
```

## 快速开始

```bash
pip install -r requirements.txt
python scripts/seed_db.py --reset
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000 进入聊天界面。

## 评测命令

**核心回归：**
```bash
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py
python scripts/run_dialogue_state_eval.py
python scripts/run_session_context_eval.py
```

**RAG：**
```bash
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_gated_rag_chat_eval.py
RAG_GATED_INTEGRATION_ENABLED=true python scripts/run_order_aware_rag_eval.py
python scripts/run_rag_scale_eval.py
```

**扩展评测：**
```bash
python scripts/run_formal_eval.py
python scripts/run_tau_style_eval.py
```

**基础设施：**
```bash
python scripts/check_postgres_compat.py
USE_REDIS_SESSION=true python scripts/run_redis_session_eval.py
python scripts/run_mcp_tools_eval.py
python scripts/mcp_server.py
```

## 文档

| 文档 | 内容 |
|---|---|
| [docs/architecture.md](docs/architecture.md) | 架构图（Mermaid） |
| [docs/final_project_summary.md](docs/final_project_summary.md) | 完整项目概览 |
| [docs/eval_system_overview.md](docs/eval_system_overview.md) | 评测体系架构 |
| [docs/interview_talk_track.md](docs/interview_talk_track.md) | 面试话术与问答 |
| [docs/resume_bullets.md](docs/resume_bullets.md) | 简历要点（中英） |
| [docs/final_demo_checklist.md](docs/final_demo_checklist.md) | 演示流程 |
| [docs/known_limitations.md](docs/known_limitations.md) | 已知限制 |
| [docs/mcp_integration.md](docs/mcp_integration.md) | MCP 集成 |
| [docs/demo_stable_v3_3.md](docs/demo_stable_v3_3.md) | Demo 稳定版 |

## 已知限制

- 非官方 tau-bench——是 tau-bench 风格领域评测，基于规则模拟。
- RAG 为离线合成数据，非实时航班信息。
- 暂无认证/权限层。
- 部分口语化表达暂未覆盖，已记录为后续意图扩展工作。
- mem0 依赖的 Qdrant 关机警告不影响评测结果。

详见 [docs/known_limitations.md](docs/known_limitations.md)。

## 技术栈

| 层 | 技术 |
|---|---|
| 框架 | FastAPI + Uvicorn |
| LLM | DeepSeek API（OpenAI 兼容协议） |
| 数据库 | SQLite（默认）/ PostgreSQL（已验证） |
| 会话 | Memory（默认）/ Redis（已验证） |
| ORM | SQLAlchemy 2.0 async |
| MCP | mcp >= 1.0.0 stdio server |
| RAG | metadata_keyword / BM25 检索器 |
| 评测 | 10 层确定性评测框架 |
