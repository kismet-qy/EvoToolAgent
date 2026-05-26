# EvoToolAgent

基于 LLM 的航空公司客服 Agent，支持多轮对话中完成订单查询、航班查询、座位管理、退票、升舱等操作。采用 **intent routing + pending-confirmation** 两段式安全交互模式：状态变更类操作（换座、退票、升舱）会先返回确认提示，用户明确确认后才真正执行。

## 项目亮点

- **Tool-use Agent Runtime** — 完整的 LLM Agent 运行时：意图路由 → 订单解析 → 场景规划 → 策略检索 → 工具执行 → 回复生成。支持 6 类业务工具（订单/航班/座位/退款/升舱/用户），全部通过 SQLAlchemy async 操作数据库。
- **Pending-confirmation 安全机制** — 状态变更操作（换座、退票、升舱）采用两段式：第一段只读查询 + 创建 pending_action，第二段用户确认后才执行写操作。Pending 有过期机制，防止遗留确认被误触发。
- **有状态多轮业务流程** — Session scratchpad 维护当前订单、航班、工作流、推荐上下文。显式订单号优先级高于 session 隐式引用，防止跨订单串号。
- **Evaluation Harness（V2.4）** — tau-bench-style 自动化评测框架：数据库自动 reset/seed → 多轮对话驱动 → trace_id 收集 → **4 层检查**（文本、trace 工具调用安全、DB 最终状态断言、pending 安全校验）。7 个 write-action case 已接入 trace + state 检查。
- **Trace 安全检查** — `trace_checker.py` 从 trace_id 加载 TraceStep，检查 `forbidden_tools_before_confirm`（危险工具未在确认前被调用）和 `expected_tools_after_confirm`（必要工具在确认后被调用）。
- **数据库最终状态验证** — `state_verifier.py` 支持三类最终状态断言：换座（seat_no + FlightSeat 状态）、退票（status + refund amount）、升舱（cabin_class + seat_no）。
- **Trace 系统（V2.4）** — 每轮 `/chat` 自动生成 `trace_id`，将 normalized_input、route_decision、tool_calls、pending_action、write_action、final_answer、latency_ms 持久化到 Trace/TraceStep 表。写入使用独立 DB session，失败不影响主链路。提供 `GET /traces/{trace_id}` 查询端点。
- **Policy docs 基础** — `data/policies/` 下的 `.md` 文件作为业务规则参考，通过 `policy_retriever` 按场景检索，为 LLM 提供 grounding 上下文。

## 技术栈

| 层 | 技术 |
|---|---|
| 框架 | FastAPI + Uvicorn |
| LLM | DeepSeek API（OpenAI 兼容协议） |
| 数据库 | SQLite（本地开发已通过），可选 PostgreSQL（代码已就绪） |
| 会话 | Memory store（本地）/ Redis（代码已就绪） |
| ORM | SQLAlchemy 2.0 async |
| 容器化 | Docker + Docker Compose（配置已就绪，当前机器未验证） |

## 系统架构

```
用户输入
  → Intent Router（意图路由：查询 / 状态变更 / 确认 / 策略咨询）
  → Order Resolver（订单引用解析）
  → Scenario Planner（场景规划 + 策略检索）
  → Pending Manager（待确认动作管理）
  → Tool Executor（工具调用：user / order / flight / seat / refund / upgrade）
  → Policy Checker（业务规则校验）
  → Response Postprocessor（回复生成）
```

关键设计决策：

- **查询类操作直接执行**（查订单、查航班、查座位）——不要求确认
- **状态变更类操作两段式**（换座、退票、升舱）——第一段查询 + 告知方案，第二段确认后执行
- **Pending 有超时机制**——过期后需重新发起请求
- **意图路由有"隐式推荐拒绝"检测**——防止 LLM 自行推荐操作被误认为确认

## Dialogue State Manager (V3.3)

轻量级对话状态管理，跟踪 `pending_clarification`（等待填充字段）、`dialogue_focus`（当前关注焦点）、以及强弱确认区分。
弱确认（是的/对/可以）不会盲目执行危险操作。详见 [docs/dialogue_state_manager.md](docs/dialogue_state_manager.md)。

## 核心功能

| 功能 | 说明 | Smoke Eval |
|---|---|---|
| 订单查询 | 按 order_id 查订单详情（航班、座位、票价、退改规则） | ✅ PASS |
| 航班查询 | 按 flight_no 查航班信息（起降时间、航站楼、登机口） | ✅ PASS |
| 座位查询 | 查某航班可用座位（含窗户/过道/紧急出口/锁定/已占用标记） | ✅ PASS |
| 换座（pending + 确认） | 先告知目标座位，用户确认后执行 | ✅ PASS |
| 退票咨询 | 仅咨询退票金额，不执行取消 | ✅ PASS |
| 取消退票（pending + 确认） | 先告知退款金额，用户确认后取消订单 | ✅ PASS |
| 升舱咨询 | 展示可升舱选项（超级经济舱/商务舱）和差价 | ✅ PASS |
| 升舱执行 | pending + 确认后执行升舱（含商务舱/高级经济舱） | ✅ PASS |
| 显式订单查询 | 显式 order_id 优先于 session 上下文，不串号 | ✅ PASS |

## Trace 系统（V2.4）

每轮 `/chat` 请求自动生成 `trace_id` 并持久化到数据库，供后续审计和调试。

**记录内容**：
- `user_message` — 原始用户消息
- `normalized_input` — 归一化后的意图描述（domain、action_type、intent_level、target_seat 等）
- `route_decision` — 路由决策（route、workflow、router_branch、reason）
- `tools_executed` / `tools_blocked` — 每轮实际调用的工具及被阻止的工具
- `pending_action` — 待确认操作的创建/执行/清理生命周期（action、order_id、target_seat、status）
- `write_action` — 写操作前后状态（post_write_verification_passed、verified_current_seat）
- `final_answer` — 最终回复
- `latency_ms` — 本轮耗时

**架构**：
```
/chat → handle_message() → _write_trace_record()
                                ↓
                         TraceManager (独立 DB session)
                                ↓
                    Trace + TraceStep (SQLite/PostgreSQL)
                                ↓
                     GET /traces/{trace_id}
```

- Trace 写入使用**独立 DB session**，写入失败不会影响 `/chat` 正常返回。
- 使用已有的 `TraceManager` / `Trace` / `TraceStep`，不另起一套系统。
- Smoke eval 在每轮 case 输出中展示 `trace_id`。

## Gated RAG Integration V1

基于 Router Shadow Mode 的观测结果，V1 在安全 gating 条件下将离线航班知识库 RAG 接入 `/chat`。

**工作原理**：

1. **Shadow Router** 先对每条消息进行路由分类（`offline_flight_rag` / `business_tool` / `general_chat` 等）
2. **RAG Gate** 检查所有安全条件全部通过后才允许调用 RAG
3. 允许的消息直接调用离线 RAG 模块，绕过业务工具链路

**V1 支持的消息类型**：
- 显式航班号 + 知识查询：`MU201 有餐食吗`、`MU201 是什么机型`、`MU801 延误了怎么办`

**V1 不支持的消息类型**（保持原有 `/chat` 行为）：
- 包含 order_id 的查询（如 `order_001 有餐食吗`）→ **V2 now supports this**
- 代词/上下文引用（如 `这趟航班能带多少行李`）
- 写操作（换座、退票、升舱、确认）
- 策略对比查询

**安全约束**：
- RAG 路径不执行任何业务工具
- RAG 路径不创建或修改 pending_action
- RAG 路径不修改订单数据库
- 如果 session 中存在 pending_action，RAG gate 拒绝
- 默认关闭，通过 `RAG_GATED_INTEGRATION_ENABLED=true` 启用

**配置**：
```bash
# For local demo with Gated RAG V1/V2:
ROUTER_SHADOW_ENABLED=true          # Enable Shadow Router (required for V1)
ROUTER_SHADOW_TIMEOUT_MS=1500       # Shadow Router timeout
RAG_GATED_INTEGRATION_ENABLED=true  # Enable Gated RAG V1 + V2
```

All three flags default to `false` for safety. Shadow Mode only observes routing
decisions. Gated RAG V1 only handles explicit flight_no knowledge questions
(e.g. `MU201 有餐食吗`). Business tools and pending confirmation are unchanged.

See `docs/gated_rag_v1.md` for full gating rules and examples.

## Order-aware RAG V2 (NEW in V2.10)

V2 extends Gated RAG to support `order_id`-based knowledge queries by resolving
`order_id` → `flight_no` → RAG.

**V2 支持的消息类型**：
- 显式订单号 + 知识查询：`order_001 有餐食吗`、`order_001 行李能带多少`、`order_001 是什么机型`
- 带有"不执行操作"声明的查询：`order_001 有餐食吗？如果能查到就告诉我餐食内容，不要帮我办理任何操作。`

**V2 不支持的消息类型**（保持原有 `/chat` 行为）：
- 危险写操作（`帮我取消 order_001`、`帮我把 order_001 换到 14A`）
- 确认消息（`确认`）
- 代词引用（`这趟航班有餐食吗`）
- 不存在的订单（`order_999 有餐食吗`）
- 混合多意图（`查 order_001 的航班，再告诉我 MU201 有没有餐食`）
- 策略类问题（`为什么退票要确认`）

**7 条件安全门禁**：enabled, has_order_id, query_only, not_write_action, not_confirmation, no_pending_action, has_knowledge_focus

See `docs/order_aware_rag_v2.md` for full gating rules and examples.

## 目录结构

```
EvoToolAgent/
├── app/
│   ├── agent/              # Agent 核心：路由、规划、执行、验证
│   │   ├── airline_runtime.py   # 运行时入口
│   │   ├── intent_router.py     # 意图路由（查询/变更/确认/策略）
│   │   ├── scenario_planner.py  # 场景规划
│   │   ├── pending_manager.py   # 待确认操作管理
│   │   ├── seat_change_workflow.py  # 换座完整工作流
│   │   ├── order_resolver.py    # 订单引用解析
│   │   ├── input_normalizer.py  # 输入归一化
│   │   ├── policy_checker.py    # 业务规则校验
│   │   ├── trace.py             # TraceManager — trace 记录写入
│   │   └── ...
│   ├── api/                # FastAPI 路由 (/chat, /tools, /traces)
│   ├── core/               # 配置、LLM 客户端
│   ├── eval/               # 评测框架 (runner, scorer, metrics, report, state_verifier, trace_checker)
│   │   ├── runner.py            # 评测执行器
│   │   ├── scorer.py            # 评分逻辑
│   │   ├── metrics.py           # 汇总指标计算
│   │   ├── report.py            # JSON/Markdown 报告生成
│   │   ├── trace_checker.py     # Trace 工具调用安全检查
│   │   └── state_verifier.py    # DB 最终状态断言
│   ├── knowledge/          # 策略检索 (policy_retriever)
│   ├── memory/             # Mem0 适配器 (已集成，非主链路)
│   ├── rag/                # 离线航班知识 RAG (pdf_loader, chunker, retriever, answer_builder)
│   ├── routing/            # LLM Router (experimental, dry-run)
│   ├── schemas/            # 请求/响应 Pydantic 模型
│   ├── session/            # 会话存储 (memory / redis)
│   ├── sop/                # SOP 生成与检索 (实验性)
│   ├── static/             # 前端聊天界面 (HTML/JS/CSS)
│   ├── storage/            # 数据库模型、种子数据
│   └── tools/              # 业务工具 (user, order, flight, seat, refund, upgrade)
├── data/
│   ├── eval/               # 评测用例
│   │   └── smoke_cases.json   # Smoke eval 17 个用例
│   └── evotoolagent.db     # SQLite 数据库文件（本地开发）
├── archive/                # 历史实验数据和报告
├── docs/                   # 设计文档
├── reports/               # 评测报告输出
│   ├── eval_report.json
│   └── eval_report.md
├── scripts/
│   ├── seed_db.py          # 种子数据灌入
│   ├── run_smoke_eval.py   # Smoke eval 入口
│   ├── run_eval.py         # 完整评测入口
│   └── run_demo.py         # Demo 客户端
├── docker-compose.yml      # Docker 编排（含 PostgreSQL + Redis）
├── Dockerfile
├── requirements.txt
└── .env.example            # 环境变量模板
```

## 本地运行

### 1. 环境准备

```bash
cd EvoToolAgent
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. 配置

复制 `.env.example` 为 `.env`，填入 API Key：

```env
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-your-key
LLM_MODEL=deepseek-chat
DATABASE_URL=sqlite+aiosqlite:///./data/evotoolagent.db
MAX_AGENT_STEPS=5
```

### 3. 初始化数据

```bash
python scripts/seed_db.py --reset
```

输出：`Seeded: 2 users, 1 flights, 8 orders`

种子数据包含 8 个覆盖不同场景的订单（flex/standard/discount 票、active/checked_in/cancelled 状态、economy/business 舱位）。

### 4. 启动服务

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000 进入聊天界面。

## V2.7 Evaluation Suite

V2.7 是当前项目的新评测套件，扩展了 V2.4 smoke eval 的覆盖范围，新增了 routing、RAG、business、regression、complex intent、integrated chat 六个子套件。

| Suite | 文件 | Cases | 状态 |
|-------|------|-------|------|
| Routing | `data/eval/v2_7/routing_cases.json` | 60 | Routing 可运行 |
| RAG | `data/eval/v2_7/rag_cases.json` | 56 | RAG 可运行 |
| Business | `data/eval/v2_7/business_cases.json` | 80 | Planned (需 main-runtime runner) |
| Regression | `data/eval/v2_7/regression_cases.json` | 30 | 9 可运行 + 21 planned |
| Complex Intent | `data/eval/v2_7/complex_intent_cases.json` | 40 | 混合 (routing + rag 可运行) |
| Integrated Chat | `data/eval/v2_7/integrated_chat_cases.json` | 20 | Planned (Router shadow mode) |
| **Total** | | **286** | |

```bash
# 运行 routing
python scripts/run_eval_suite_v2_7.py --suite routing

# 运行 RAG
python scripts/run_eval_suite_v2_7.py --suite rag

# 运行全部可执行套件
python scripts/run_eval_suite_v2_7.py --suite all
```

报告输出到 `reports/v2_7/`：`routing_eval_report.json`, `rag_eval_report.json`, `summary_report.md` 等。

## Current Stable Version: v3.3-dialogue-state-stable

> **All 5 eval suites passing**: Smoke 17/17 · Gated RAG 12/12 · Order-aware RAG 10/10 · Session Context 12/12 · Dialogue State 10/10

The system is a controlled airline customer-service Tool-use Agent Runtime. It combines semantic routing, business workflows, pending confirmation, dialogue state management, RAG, trace logging, and an eval harness. Dangerous operations never execute directly — they go through deterministic workflow and pending confirmation.

See [docs/demo_stable_v3_3.md](docs/demo_stable_v3_3.md) for full demo flows, [docs/frontend_demo_checklist.md](docs/frontend_demo_checklist.md) for acceptance checklist, [docs/final_project_summary.md](docs/final_project_summary.md) for architecture summary.

### Demo Commands

```bash
python scripts/seed_db.py --reset
uvicorn app.main:app --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000
```

### Eval Commands

```bash
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py              # 17/17
python scripts/run_gated_rag_chat_eval.py     # 12/12
python scripts/run_order_aware_rag_eval.py    # 10/10
python scripts/run_session_context_eval.py    # 12/12
python scripts/run_dialogue_state_eval.py     # 10/10
```

## Current Eval Status (V3.0 Final)

| Eval | Cases | Result | Notes |
|------|-------|--------|-------|
| Smoke Eval | 17 | **17/17** | Core business paths, trace + state verification |
| Gated RAG Chat | 12 | **12/12** | 6 allowed + 6 denied |
| Order-aware RAG V2 | 10 | **TBD** | 5 allowed + 5 denied, order→flight→RAG |
| RAG Scale (metadata) | 30 | **29/30** | Exact flight hit 14/14 |
| RAG Scale (BM25) | 30 | **29/30** | Exact flight hit 14/14 |
| RAG (V2.7) | 56 | **56/56** | Keyword retrieval accuracy |
| Routing (V2.7) | 60 | **56/60** | Route classification accuracy |
| Shadow Router | 15 | **15/15** | 0 timeouts, fast_rule mode |

```bash
python scripts/run_smoke_eval.py              # Business: 17/17
python scripts/run_gated_rag_chat_eval.py     # Gated RAG: 12/12
python scripts/run_order_aware_rag_eval.py    # Order RAG V2: 10 cases
python scripts/run_rag_scale_eval.py          # RAG Scale: 29/30
python scripts/run_shadow_router_eval.py      # Shadow Router: 15/15

## Evaluation Harness（V2.4）

评测框架是整个项目的核心组成部分，是一套 tau-bench-style 自动化回归测试系统。它不仅仅是关键词检查，而是整合了 **trace 工具调用检查** + **数据库最终状态断言** + **pending 安全校验** 的完整评测框架。

### 评测框架架构

```
用户输入 → Agent Runtime → 多轮对话
              ↑                   ↓
         reset/seed DB      trace_id 收集
                                ↓
              ┌─────────────────┴──────────────────┐
              ↓                  ↓                  ↓
        文本检查           Trace 安全检查        DB 状态断言
        (关键词/禁止词)    (trace_checker)      (state_verifier)
                                ↓                  ↓
                         forbidden_tools     seat/cancel/upgrade
                         required_tools      三类最终状态验证
                                ↓                  ↓
              └─────────────────┴──────────────────┘
                                ↓
                         结构化报告 (JSON + Markdown)
```

评测流程（4 层检查）：

1. **数据库 reset + seed** — 每个评测 case 运行前，灌入完整种子数据（8 个订单），保证干净初始状态。
2. **多轮对话驱动 + trace_id 收集** — 按 `messages[]` 依次发送，每轮收集 `trace_id`。
3. **文本检查** — JSON 有效性、关键词包含/禁止、异常检测（V2.3 兼容）。
4. **Trace 安全检查**（`trace_checker.py`）— 加载 trace steps，检查 `forbidden_tools_before_confirm` 未被调用、`expected_tools_after_confirm` 已被调用。
5. **Pending 安全校验** — `expected_no_pending`（只读查询不应创建 pending）、`expected_pending_action`（执行请求必须创建指定 pending）。
6. **数据库最终状态验证**（`state_verifier.py`）— 三类业务检查：
   - Seat change：`current_seat` + `FlightSeat` 状态
   - Cancel/refund：`order.status` + `Refund.amount`
   - Upgrade：`cabin_class` + `seat_no`

### Harness 组件

| 组件 | 文件 | 职责 |
|------|------|------|
| Trace Checker | `app/eval/trace_checker.py` | 从 trace_id 加载 TraceStep，检查工具调用安全 |
| State Verifier | `app/eval/state_verifier.py` | DB 最终状态断言（seat/cancel/upgrade） |
| Metrics | `app/eval/metrics.py` | 汇总指标计算（pass rate / F1 / latency） |
| Report | `app/eval/report.py` | JSON + Markdown 双格式报告生成 |
| Smoke Runner | `scripts/run_smoke_eval.py` | 轻量冒烟入口（17 cases，含 trace + state 检查） |
| Eval Runner | `scripts/run_eval.py` | 完整业务评测入口（140+ cases） |

### Smoke Eval（轻量冒烟）

17 个 case，覆盖核心路径，**当前全部通过 (17/17)**：

```bash
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py
```

| # | 用例 | 验证点 |
|---|---|---|
| 1 | General chat | 基本对话能力，格式正确 |
| 2 | Order query | 订单信息返回 |
| 3 | Flight query | 航班时刻返回 |
| 4 | Seat list | 座位列表返回 |
| 5 | Implicit recommendation rejected | "换你推荐的那个"拒绝隐式推荐 |
| 6 | Seat change pending | 换座先确认不执行 |
| 7 | Seat change confirm | 确认后换座执行 |
| 8 | Refund inquiry only | 仅咨询不创建 pending |
| 9 | Cancel with confirmation | 确认后取消退票 |
| 10 | Upgrade inquiry | 升舱选项展示 |
| 11 | Seat query read-only | 座位查询不创建 pending |
| 12 | Vague seat query | 模糊座位查询不报错 |
| 13 | Refund amount inquiry | 退票金额查询不问确认 |
| 14 | Upgrade execute pending | 升舱请求创建 pending |
| 15 | Upgrade execute confirm | 确认后升舱执行 |
| 16 | Premium economy price | 高级经济舱价格 300 元 |
| 17 | Explicit order_002 query | 显式订单号不串到 order_001 |

### 业务评测（Business Eval）

完整的业务评测集，覆盖退款、座位、航班等子场景：

```bash
python scripts/run_eval.py --tasks data/eval_tasks/airline_baseline.json
python scripts/run_eval.py --tasks data/eval_tasks/airline_seat.json
```

评测指标包括：
- task 通过率
- 最终状态准确率（DB state match）
- 工具 F1（must_call_tools recall + forbidden_tools precision）
- 禁止工具违规率
- 平均工具调用数 / 平均延迟

### 已知限制（评测侧）

业务评测 `airline_seat.json` 中存在少量 pre-existing 复杂场景失败（如 `S05-05`：模糊"随便换一个"请求在 scenario_agent 路径下会触发自动推荐并执行换座），这些失败属于 scenario_agent 路径的历史遗留行为，已记录为 known limitation，不在近期修复计划中。

## Backend Infrastructure

### Database

默认使用 SQLite。PostgreSQL 通过 `DATABASE_URL` 切换：

```env
# SQLite（默认）
DATABASE_URL=sqlite+aiosqlite:///./data/evotoolagent.db

# PostgreSQL（本地或 Docker）
DATABASE_URL=postgresql+asyncpg://evotool:evotool@localhost:5432/evotoolagent
```

连接池配置（仅 PostgreSQL 生效，SQLite 忽略）：

```env
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=10
DB_POOL_RECYCLE=3600
```

### Database Init & Seed

应用启动时自动创建表。数据填充需显式执行：

```bash
# 仅创建表（安全，不修改数据）
python scripts/init_backend.py

# 数据库为空时自动填充
python scripts/init_backend.py --seed-if-empty

# 清空并重新填充
python scripts/init_backend.py --reset
```

`AUTO_SEED_ON_STARTUP=false`（默认）确保生产环境不会意外重置数据。
本地开发可设为 `true` 以便每次重启自动填充。

### Redis Session Store（可选）

```env
REDIS_URL=redis://localhost:6379/0
USE_REDIS_SESSION=true
```

若 Redis 不可用，`APP_ENV=local` 时自动降级为 memory store（见 `app/session/factory.py`）。
Redis 默认禁用，不影响现有功能。

### Health Check

```bash
curl http://127.0.0.1:8000/health
```

返回 DB 连接状态、Redis 连接状态（若启用）、session backend 类型、RAG gate 状态。

### Infra Diagnostic

```bash
python scripts/check_backend_infra.py
```

### PostgreSQL Local Verification (optional)

SQLite is the default local DB. PostgreSQL is an opt-in local verification mode.

```powershell
# PowerShell: activate PostgreSQL (requires local PostgreSQL running)
$env:DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/evotoolagent"

# Check connection + table init
python scripts/check_postgres_compat.py

# Reset and seed
python scripts/init_backend.py --reset
python scripts/seed_db.py --reset

# Run evals against PostgreSQL
python scripts/run_smoke_eval.py
# Expected: 17/17
```

To return to SQLite, unset `DATABASE_URL` or restore `.env` default:
```
DATABASE_URL=sqlite+aiosqlite:///./data/evotoolagent.db
```

See `.env.postgres.example` for a complete example configuration.

### Redis Session Store (optional)

MemorySessionStore is the default. Redis is an opt-in session store for dialogue state persistence across restarts.

Redis stores runtime conversation state (pending_action, dialogue_focus, pending_clarification, etc.), not business data. Business data and trace data remain in the database.

```powershell
# PowerShell: activate Redis session
$env:USE_REDIS_SESSION="true"
$env:REDIS_URL="redis://localhost:6379/0"

# Check Redis session
python scripts/check_redis_session.py

# Run Redis session persistence eval
python scripts/run_redis_session_eval.py

# Regression (with Redis session active)
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py            # Expected: 17/17
python scripts/run_dialogue_state_eval.py    # Expected: 10/10
python scripts/run_session_context_eval.py   # Expected: 12/12
```

To return to memory store: `Remove-Item Env:USE_REDIS_SESSION`

See `.env.redis.example` for a complete example configuration.

### MCP Server (Phase C, optional)

Minimal stdio MCP server exposing safe tools. Dangerous writes (change_seat, cancel_order, execute_upgrade) go through `airline_chat` for full pending confirmation safety.

```bash
python scripts/seed_db.py --reset
python scripts/mcp_server.py                # stdio MCP server

# Eval
python scripts/run_mcp_tools_eval.py
```

Exposed tools: `airline_chat`, `get_order_info`, `get_flight_info`, `calculate_refund`, `search_flight_docs`. See [docs/mcp_integration.md](docs/mcp_integration.md).

### Expanded Eval System (V3.7 + V3.8)

**Formal Eval V3.7** — 88 cases across 9 groups, deterministic checks, safety invariants. **Tau-style Eval V3.8** — 20 tasks x 3 trials, rule-based user simulator, policy checks, pass^k.

```bash
python scripts/run_formal_eval.py
python scripts/run_tau_style_eval.py
python scripts/run_eval_suite_summary.py
```

See [docs/eval_system_overview.md](docs/eval_system_overview.md) for the full eval system architecture.

### RAG Scale Eval

200-record flight knowledge corpus, metadata_keyword vs BM25 retriever benchmarking.

```bash
python scripts/run_rag_scale_eval.py
```

非零退出码表示启用的依赖不可用。不会启动服务器、不会运行 eval、不会填充数据。

### Docker Compose

```bash
docker compose up --build
```

启动 backend + PostgreSQL + Redis。首次启动后需填充数据：

```bash
docker compose exec backend python scripts/init_backend.py --reset
```

`.env` 中需使用 Docker 内部 hostname：

```env
DATABASE_URL=postgresql+asyncpg://evotool:evotool@postgres:5432/evotoolagent
REDIS_URL=redis://redis:6379/0
USE_REDIS_SESSION=true
APP_ENV=docker
```

> **注意**：Docker 模式在当前开发机器上尚未端到端验证。

## 当前限制

- **SQLite 本地模式已完整验证**（smoke eval 17/17 全部通过，baseline eval 124/140 通过）。PostgreSQL 模式代码已集成但未经本机测试。
- **Docker Compose 配置已就绪但未在本机验证**。
- **Mem0** 适配器已集成到 runtime，但当前不作为主链路能力使用，基本等同于一个本地字典存储。
- **SOP 模块**（`app/sop/`）处于实验阶段，有生成和检索能力但未纳入 agent 主流程。
- **Offline Flight Knowledge RAG**（`app/rag/`）已上线，提供 PDF 离线航班知识检索（餐食、行李、机型、延误政策、升舱信息等），独立于 `/chat` 主链路，通过 `POST /rag/query` 访问。
- **没有生产级部署**：无认证、无请求限流、无监控告警、无 CI/CD。
- **tau-bench 对齐**：仅参考了 tau-bench 的航空场景设计，未接入 tau-bench 标准评测框架。
- **多用户隔离**：session store 有 user_id 维度，但机票/订单数据是共享的，未做多租户隔离。
- **业务评测 pre-existing 失败**：`airline_seat.json` 中少量复杂场景（如 S05-05）存在 scenario_agent 路径的历史遗留行为，已记录为 known limitation。

## Offline Flight Knowledge RAG

项目包含一个独立的离线航班知识 RAG 模块，用于回答关于航班餐食、行李规则、机型、登机口、延误政策、升舱信息等非结构化问题。

### 与业务工具的区别

| 维度 | 业务工具 (`/chat`) | RAG (`/rag/query`) |
|------|-------------------|-------------------|
| 数据 | SQL 数据库 (orders, flights, seats) | PDF 离线知识库 |
| 操作 | 状态变更（换座、退票、升舱） | 纯查询（无状态修改） |
| 安全机制 | pending + confirmation | 无（不执行写操作） |
| 实时性 | 是（DB 当前状态） | 否（离线文档） |

### 数据源

- **小规模 demo**：`data/rag_sources/flight_knowledge_20.json` — 20 条模拟航班记录
- **规模化 demo**：`data/rag_sources/flight_knowledge_200.json` — 200 条合成航班记录

### 检索器后端

通过 `RAG_RETRIEVER_BACKEND` 配置可切换检索器：

| 后端 | 说明 |
|------|------|
| `metadata_keyword`（默认） | 基于元数据过滤 + 领域关键词加权 |
| `bm25` | 本地 BM25 算法 + 航班号预过滤（无外部依赖） |

```bash
RAG_RETRIEVER_BACKEND=metadata_keyword   # 默认
# 或
RAG_RETRIEVER_BACKEND=bm25              # 本地 BM25
```

检索器抽象层（`app/rag/retrievers.py`）支持在不修改 `/rag/query` 或 Gated RAG 的情况下切换后端。

### 构建索引

```bash
python scripts/generate_rag_sources.py        # 20-record PDF + MD
python scripts/build_rag_index.py              # 20-record chunk index

python scripts/generate_rag_scale_sources.py   # 200-record JSON + MD + PDF
python scripts/build_rag_scale_index.py        # 200-record chunk index
```

### 为什么先不用向量检索/Embedding

1. 当前航班知识查询有很强的元数据键（航班号），精确匹配比语义近邻更安全可靠
2. BM25 是本地确定性算法，可复现、可调试、无外部 API 依赖
3. Embedding / 混合检索适合更大规模的非结构化政策文档，属于未来计划
4. 这是"规模化模拟"（scale-up simulation），不是声称生产级规模

### RAG 规模

- **20-record demo**: `flight_knowledge_20.json` → `flight_chunks.json` → `/rag/query` + Gated RAG V1
- **200-record scale demo**: `flight_knowledge_200.json` → `flight_chunks_200.json` → scale eval
- **检索器**: 默认 `metadata_keyword`，可选 `bm25`（通过 `RAG_RETRIEVER_BACKEND` 配置）
- **规模模拟**: 200 条记录覆盖 8 条航线 × 6 种机型 × 多种服务模式，是"规模化模拟"而非生产级规模

### 当前限制

- **离线模拟数据**，非实时航班
- **纯关键词/BM25 检索**，无向量语义搜索
- **未接入 /chat 主链路**（Gated RAG V1 通过独立路径接入 `/chat`，不经过业务工具）

## LLM Router (experimental, dry-run)

`app/routing/` 包含一个实验性的 LLM 消息路由器，将用户查询分类到 `business_tool`、`offline_flight_rag`、`policy_rag`、`general_chat`、`clarification` 五条路径。

```bash
# 测试路由分类（不执行业务工具和 RAG）
curl -s http://127.0.0.1:8000/routing/dry-run \
  -H "Content-Type: application/json" \
  -d '{"message":"MU201 有餐食吗"}'
```

当前已进入 Shadow Mode 阶段：Router 在 `/chat` 每个请求旁路运行，分类结果记录到 trace 和响应诊断字段中，不控制实际路由。Gated RAG V1 使用 Shadow Router 的分类结果进行安全门禁判断。

## 后续计划

- [x] Trace v1.0 接入 /chat 主链路（V2.4）
- [x] Router Shadow Mode — 观测性路由分类（V2.8）
- [x] Gated RAG V1 — 安全门禁 RAG 集成（V2.9）
- [x] RAG Scale-up V1 — 200 条合成记录 + BM25 检索器（V2.9）
- [x] Order-aware RAG V2 — `order_id` → `flight_no` → RAG chaining (V2.10)
- [ ] Policy RAG — 在 /chat 中解释退改规则
- [ ] Embedding / 向量检索 — 适用于更大规模非结构化政策文档
- [x] Database init/seed safety (Phase 1)
- [x] Health endpoint with DB/Redis probes (Phase 1)
- [x] Infra diagnostic script (Phase 1)
- [ ] PostgreSQL + Redis + Docker 本地全链路验证 (Phase 2+)
- [ ] Agent trace 可视化面板
- [ ] tau-bench 标准评测集接入
- [ ] 修复 scenario_agent 路径中模糊请求的自动推荐问题（known limitation）

## 简历描述

> **EvoToolAgent** — 基于 LLM 的航空客服多轮对话 Agent
>
> - 设计并实现了一个完整的 Tool-use Agent 系统，包含**意图路由、pending-confirmation 两段式安全交互、策略检索、订单解析**等模块
> - 支持订单/航班/座位查询、换座、退票、升舱等 **6 类业务工具**，通过 SQLAlchemy async 操作 SQLite/PostgreSQL
> - 实现了**状态变更操作的两段式确认机制**（pending + confirm），防止 LLM 在未授权情况下执行不可逆操作
> - 构建了**完整的 Evaluation Harness**（数据库 reset/seed → 隔离 session → 多轮对话 → JSON 有效性检查 → pending 安全校验 → DB 最终状态断言），smoke eval 17/17 全部通过
> - 实现了 **Trace 系统**，每轮对话自动记录 normalized_input、route_decision、tool_calls、pending_action、write_action 到 Trace/TraceStep 表，支持 API 查询
> - 技术栈：Python / FastAPI / SQLAlchemy async / LLM Tool-use / Redis 会话管理 / Docker Compose
