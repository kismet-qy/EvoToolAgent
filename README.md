# EvoToolAgent

基于 LLM 的航空公司客服 Agent，支持多轮对话中完成订单查询、航班查询、座位管理、退票、升舱等操作。采用 **intent routing + pending-confirmation** 两段式安全交互模式：状态变更类操作（换座、退票、升舱）会先返回确认提示，用户明确确认后才真正执行。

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
| 升舱执行 | pending + 确认后执行升舱 | 代码已就绪 |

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
│   │   └── ...
│   ├── api/                # FastAPI 路由 (/chat, /tools, /traces)
│   ├── core/               # 配置、LLM 客户端
│   ├── eval/               # 评测框架 (runner, scorer, metrics, report)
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
│   │   └── smoke_cases.json   # Smoke eval 10 个用例
│   └── evotoolagent.db     # SQLite 数据库文件（本地开发）
├── archive/                # 历史实验数据和报告
├── docs/                   # 设计文档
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

## Smoke Eval

轻量冒烟测试，覆盖 10 个核心场景：

```bash
python scripts/run_smoke_eval.py
```

| # | 用例 | 验证点 |
|---|---|---|
| 1 | General chat | 基本对话能力 |
| 2 | Order query | 订单信息返回 |
| 3 | Flight query | 航班时刻返回 |
| 4 | Seat list | 座位列表返回 |
| 5 | Implicit recommendation rejected | 拒绝隐式推荐 |
| 6 | Seat change pending | 换座先确认不执行 |
| 7 | Seat change confirm | 确认后换座执行 |
| 8 | Refund inquiry only | 仅咨询不取消 |
| 9 | Cancel with confirmation | 确认后取消退票 |
| 10 | Upgrade inquiry | 升舱选项展示 |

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

- **仅 SQLite 本地模式已完整验证**（smoke eval 10/10）。PostgreSQL 模式代码已集成但未经本机测试。
- **Docker Compose 配置已就绪但未在本机验证**。
- **Mem0** 适配器已集成到 runtime，但当前不作为主链路能力使用，基本等同于一个本地字典存储。
- **SOP 模块**（`app/sop/`）处于实验阶段，有生成和检索能力但未纳入 agent 主流程。
- **没有生产级部署**：无认证、无请求限流、无监控告警、无 CI/CD。
- **tau-bench 对齐**：仅参考了 tau-bench 的航空场景设计，未接入 tau-bench 标准评测框架。
- **多用户隔离**：session store 有 user_id 维度，但机票/订单数据是共享的，未做多租户隔离。

## 后续计划

- [ ] 在本地 Docker 环境完成 PostgreSQL + Redis 全链路验证
- [ ] 接入 tau-bench 标准评测集并跑通 baseline
- [ ] 将 SOP 检索结果注入 agent 规划流程
- [ ] 补充 seat change execute 和 upgrade execute 的 smoke eval 用例
- [ ] 添加 agent trace 可视化面板
- [ ] 添加多轮跨 session 的用户记忆能力（Mem0 实际接入）

## 简历描述

> **EvoToolAgent** — 基于 LLM 的航空客服多轮对话 Agent
>
> - 设计并实现了一个完整的 Tool-use Agent 系统，包含**意图路由、pending-confirmation 两段式安全交互、策略检索、订单解析**等模块
> - 支持订单/航班/座位查询、换座、退票、升舱等 **6 类业务工具**，通过 SQLAlchemy async 操作 SQLite/PostgreSQL
> - 实现了**状态变更操作的两段式确认机制**（pending + confirm），防止 LLM 在未授权情况下执行不可逆操作
> - 编写了 **10 个 smoke eval 用例**覆盖核心场景，全部通过
> - 技术栈：Python / FastAPI / SQLAlchemy async / LLM Tool-use / Redis 会话管理 / Docker Compose
