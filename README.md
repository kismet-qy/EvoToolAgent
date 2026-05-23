# EvoToolAgent

基于 LLM 的航空公司客服 Agent，支持多轮对话中完成订单查询、航班查询、座位管理、退票、升舱等操作。采用 **intent routing + pending-confirmation** 两段式安全交互模式：状态变更类操作（换座、退票、升舱）会先返回确认提示，用户明确确认后才真正执行。

## 项目亮点

- **Tool-use Agent Runtime** — 完整的 LLM Agent 运行时：意图路由 → 订单解析 → 场景规划 → 策略检索 → 工具执行 → 回复生成。支持 6 类业务工具（订单/航班/座位/退款/升舱/用户），全部通过 SQLAlchemy async 操作数据库。
- **Pending-confirmation 安全机制** — 状态变更操作（换座、退票、升舱）采用两段式：第一段只读查询 + 创建 pending_action，第二段用户确认后才执行写操作。Pending 有过期机制，防止遗留确认被误触发。
- **有状态多轮业务流程** — Session scratchpad 维护当前订单、航班、工作流、推荐上下文。显式订单号优先级高于 session 隐式引用，防止跨订单串号。
- **Evaluation Harness** — 完整的评测框架：数据库自动 reset/seed、隔离 session、多轮对话驱动、JSON 有效性检查、pending 安全校验、最终数据库状态断言。详见 [Evaluation Harness](#evaluation-harness) 章节。
- **数据库最终状态验证** — 评测不仅检查 Agent 的文本回复，还直接查询 SQLite 数据库验证操作是否真正生效（如座位号是否变更、订单状态是否正确）。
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
│   ├── eval/               # 评测框架 (runner, scorer, metrics, report, state_verifier)
│   │   ├── runner.py            # 评测执行器
│   │   ├── scorer.py            # 评分逻辑
│   │   ├── metrics.py           # 汇总指标计算
│   │   ├── report.py            # JSON/Markdown 报告生成
│   │   └── state_verifier.py    # DB 最终状态断言
│   ├── knowledge/          # 策略检索 (policy_retriever)
│   ├── memory/             # Mem0 适配器 (已集成，非主链路)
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

## Evaluation Harness

评测框架是整个项目的核心组成部分，远不止一个轻量冒烟脚本。它提供完整的自动化回归测试能力，确保每次代码修改后业务逻辑不被破坏。

### 评测框架架构

```
用户输入 → Agent Runtime → 多轮对话 → 回复检查 + DB 状态断言
              ↑
         reset/seed DB
              ↑
      隔离 session 创建
```

评测流程：

1. **数据库 reset + seed** — 每个评测 case 运行前，清空数据库并按指定 `initial_state_id`（或完整种子脚本）灌入数据，保证每个 case 在干净的初始状态上执行。
2. **加载评测 case** — 从 `data/eval/smoke_cases.json`（轻量冒烟）或 `data/eval_tasks/airline_*.json`（业务评测）加载用例定义。
3. **创建隔离 session** — 每个 case 使用独立的 `session_id`，case 之间互不干扰。
4. **多轮对话驱动** — 按 `messages` 数组依次发送消息给 Agent，复用同一个 session，模拟真实多轮交互。
5. **回复内容检查** — 检查 Agent 响应 JSON 有效性、是否包含/不包含指定关键词、是否有异常抛出。
6. **Pending 安全校验** — 验证只读查询不会创建 pending_action，不会生成"是否确认执行"类诱导确认语言。
7. **数据库最终状态验证**（业务评测）— 直接查询 SQLite，断言订单状态、座位号、退款记录等字段是否符合预期。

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

## PostgreSQL / Redis / Docker（可选）

### PostgreSQL

`.env` 中切换：

```env
# SQLite（默认）
DATABASE_URL=sqlite+aiosqlite:///./data/evotoolagent.db

# PostgreSQL
DATABASE_URL=postgresql+asyncpg://evotool:evotool@localhost:5432/evotoolagent
```

`asyncpg` 已在 `requirements.txt` 中声明。

### Redis Session Store

```env
REDIS_URL=redis://localhost:6379/0
USE_REDIS_SESSION=true
```

若 Redis 不可用，`APP_ENV=local` 时自动降级为 memory store（见 `app/session/factory.py`）。

### Docker Compose

```bash
docker compose up -d
```

启动 backend + PostgreSQL + Redis 全套服务。`.env` 中需使用 Docker 内部 hostname 的数据库地址：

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
- **没有生产级部署**：无认证、无请求限流、无监控告警、无 CI/CD。
- **tau-bench 对齐**：仅参考了 tau-bench 的航空场景设计，未接入 tau-bench 标准评测框架。
- **多用户隔离**：session store 有 user_id 维度，但机票/订单数据是共享的，未做多租户隔离。
- **业务评测 pre-existing 失败**：`airline_seat.json` 中少量复杂场景（如 S05-05）存在 scenario_agent 路径的历史遗留行为，已记录为 known limitation。

## 后续计划

- [x] Trace v1.0 接入 /chat 主链路（V2.4）
- [ ] 添加 agent trace 可视化面板（前端展示 trace steps）
- [ ] 在本地 Docker 环境完成 PostgreSQL + Redis 全链路验证
- [ ] 接入 tau-bench 标准评测集并跑通 baseline
- [ ] 将 SOP 检索结果注入 agent 规划流程
- [ ] 修复 scenario_agent 路径中模糊请求的自动推荐问题（known limitation）
- [ ] 添加多轮跨 session 的用户记忆能力（Mem0 实际接入）

## 简历描述

> **EvoToolAgent** — 基于 LLM 的航空客服多轮对话 Agent
>
> - 设计并实现了一个完整的 Tool-use Agent 系统，包含**意图路由、pending-confirmation 两段式安全交互、策略检索、订单解析**等模块
> - 支持订单/航班/座位查询、换座、退票、升舱等 **6 类业务工具**，通过 SQLAlchemy async 操作 SQLite/PostgreSQL
> - 实现了**状态变更操作的两段式确认机制**（pending + confirm），防止 LLM 在未授权情况下执行不可逆操作
> - 构建了**完整的 Evaluation Harness**（数据库 reset/seed → 隔离 session → 多轮对话 → JSON 有效性检查 → pending 安全校验 → DB 最终状态断言），smoke eval 17/17 全部通过
> - 实现了 **Trace 系统**，每轮对话自动记录 normalized_input、route_decision、tool_calls、pending_action、write_action 到 Trace/TraceStep 表，支持 API 查询
> - 技术栈：Python / FastAPI / SQLAlchemy async / LLM Tool-use / Redis 会话管理 / Docker Compose
