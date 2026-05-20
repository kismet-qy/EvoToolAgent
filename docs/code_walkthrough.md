# EvoToolAgent 代码执行流程详解

## 项目简介

EvoToolAgent 是一个**航空公司客服助手 MVP**，用 FastAPI 构建。核心能力：用户发一条自然语言消息（如"我想取消 order_001 并退款"），后端通过 **LLM + 工具调用** 的多轮循环，自动查询数据库、计算退款、检查业务规则，最终执行取消操作并返回结果。

---

## 一、按一次 /chat 请求的真实执行顺序，逐文件讲解

### 第 1 步：启动时 — `app/main.py` 生命周期

**它负责什么**  
整个 FastAPI 应用的入口。定义服务器启动/关闭时要做的事情，并挂载三个路由模块。

**它被谁调用**  
 никто — 它是程序入口。当你运行 `uvicorn app.main:app` 时，ASGI 服务器直接读这个文件。

**它调用了谁**  
- `app.storage.database.init_db()` — 创建数据库表
- `app.storage.seed.seed_database()` — 写入 mock 数据
- `app.api.chat`、`app.api.tools`、`app.api.traces` — 注册三个路由模块

**输入**  
无（由 uvicorn 命令行启动）

**输出**  
一个运行中的 FastAPI 应用，监听 `http://127.0.0.1:8000`

**启动时发生了什么（lifespan 函数）：**

```
uvicorn 启动
  → init_db()       # 检查 data/evotoolagent.db 是否存在，没有就建表
  → seed_database() # 插入 user_001、flight_001、order_001（幂等，重复启动不会重复插入）
  → 服务器开始接受请求
  → 服务器关闭时 → close_db() 释放数据库连接
```

---

### 第 2 步：请求发起 — `scripts/run_demo.py`

**它负责什么**  
一个**独立的客户端脚本**，用 `httpx` 向 FastAPI 服务器发送 HTTP 请求，模拟真实用户操作。

**它被谁调用**  
开发者手动运行：`python scripts/run_demo.py`

**它调用了谁**  
- `GET /health` — 健康检查
- `POST /tools/call` — 手动测试 `get_order_info` 工具
- `POST /chat` — **核心请求**，发送取消订单的指令
- `GET /traces/{trace_id}` — 查询执行记录

**输入**  
无（硬编码了请求参数）

**输出**  
终端打印出每一步的请求和响应，最后展示完整的 trace 记录。

**关键代码片段解读：**
```python
chat_request = {
    "user_id": "user_001",
    "message": "我想取消 order_001，请先帮我查一下能退多少钱，如果可以就取消。",
}
resp = await client.post(f"{BASE_URL}/chat", json=chat_request)
```
这条 HTTP POST 请求就是整个系统运转的起点。

---

### 第 3 步：请求模型校验 — `app/schemas/chat.py`

**它负责什么**  
定义 `/chat` 接口的**请求格式**和**响应格式**。FastAPI 收到 JSON 后，会自动用 Pydantic 校验字段是否存在、类型是否正确。

**它被谁调用**  
`app/api/chat.py` 中的路由函数签名引用了这些模型。

**它调用了谁**  
无 — 纯数据定义，不调用任何逻辑。

**输入**  
HTTP 请求体 JSON → FastAPI 自动反序列化为 `ChatRequest` 对象

**输出**  
`ChatResponse` 对象 → FastAPI 自动序列化为 JSON 返回给客户端

**两个模型：**
| 模型 | 字段 | 说明 |
|------|------|------|
| `ChatRequest` | `user_id: str`, `message: str` | 请求体：谁发的、发了什么 |
| `ChatResponse` | `trace_id: str`, `answer: str`, `status: str` | 响应体：追踪ID、最终回答、状态 |

---

### 第 4 步：路由处理 — `app/api/chat.py`

**它负责什么**  
处理 `POST /chat` 请求。创建 TraceManager、调用 Agent 主循环、返回结果。

**它被谁调用**  
FastAPI 框架 — 当 HTTP 请求 `POST /chat` 到达时，框架根据 `@router.post("/chat")` 自动路由到这里。

**它调用了谁**  
- `TraceManager(db, user_input)` — 创建追踪记录器
- `run_agent_loop(db, user_id, message, trace_mgr)` — **核心！** 启动 Agent 主循环

**输入**  
`ChatRequest`（已由 FastAPI 校验）+ `AsyncSession`（由 FastAPI 依赖注入自动提供）

**输出**  
`ChatResponse`（包含 trace_id、answer、status）

**执行流程（4 步）：**
```
1. 创建 TraceManager，初始化一条 trace 记录（status="running"）
2. 调用 run_agent_loop() → 返回最终回答
3. 如果过程中抛异常 → 捕获，标记 trace 为 failed
4. 返回 ChatResponse 给客户端
```

---

### 第 5 步：Agent 主循环 — `app/agent/loop.py`

**它负责什么**  
这是整个系统的**大脑**。它不停地和 LLM 对话：把用户消息发给 LLM → LLM 说要调什么工具 → 执行工具 → 把结果再发给 LLM → 重复，直到 LLM 说最终回答。

**它被谁调用**  
`app/api/chat.py` 的 `chat()` 函数

**它调用了谁**  
- `build_system_prompt()` — 构建系统提示词（告诉 LLM 它是谁、能调哪些工具、输出格式是什么）
- `chat_completion(messages)` — 发送消息给 LLM（`app/core/llm.py`）
- `parse_llm_response(content)` — 解析 LLM 返回的 JSON
- `execute_tool(db, tool_name, tool_args)` — 执行 LLM 指定的工具（`app/agent/executor.py`）
- `trace_manager.add_step()` / `finish()` / `fail()` — 记录每一步的执行情况

**输入**  
`db`（数据库会话）、`user_id`、`user_message`、`trace_manager`

**输出**  
`str` — LLM 的最终回答（中文文本）

**核心循环逻辑（伪代码）：**
```
messages = [系统提示词, 用户消息]
循环最多 MAX_AGENT_STEPS(5) 次:
    1. 把所有 messages 发给 LLM
    2. 解析 LLM 的 JSON 回复
    3. 如果解析失败 → 重试一次
    4. 如果 type == "final_answer" → 记录成功，返回回答文本
    5. 如果 type == "tool_call" → 执行工具，把结果加入 messages，继续循环
    6. 否则 → 报错
如果循环耗尽 → 返回"达到最大步数"的错误
```

**系统提示词要点：**
- 告诉 LLM 它是"航空公司客服助手"
- 列出所有可用工具（从 `TOOL_DESCRIPTIONS` 注册表读取）
- **强制 JSON 格式**：`{"type": "tool_call", ...}` 或 `{"type": "final_answer", ...}`
- **业务约束**：取消前必须先算退款、confirm 必须为 true、final_answer 用中文

**JSON 解析的三层容错策略（`parse_llm_response`）：**
1. 直接 `json.loads(content)` — LLM 返回了纯 JSON
2. 提取 ` ```json ... ``` ` 代码块中的内容 — LLM 用 markdown 包裹了 JSON
3. 找到第一个 `{` 和最后一个 `}` 之间的内容 — LLM 在 JSON 前后加了废话

---

### 第 6 步：LLM 调用 — `app/core/llm.py`

**它负责什么**  
封装对 LLM API 的调用。使用 OpenAI-compatible 协议，所以可以对接任何兼容的 API（DeepSeek、OpenAI、本地模型等）。

**它被谁调用**  
`app/agent/loop.py` 的 `run_agent_loop()`

**它调用了谁**  
OpenAI SDK 的 `client.chat.completions.create()`

**输入**  
`messages: list[dict]` — 对话历史，格式为 `[{"role": "system/user/assistant", "content": "..."}]`

**输出**  
`str` — LLM 的回复文本

**关键配置（来自 `app/core/config.py`）：**
- `LLM_BASE_URL` — API 地址（默认 DeepSeek: `https://api.deepseek.com/v1`）
- `LLM_API_KEY` — API 密钥（从 `.env` 文件加载）
- `LLM_MODEL` — 模型名称（默认 `deepseek-chat`）
- `temperature=0.1` — 低温，让输出更确定、JSON 格式更稳定

---

### 第 7 步：工具执行调度 — `app/agent/executor.py`

**它负责什么**  
接收 LLM 要求的工具名和参数，找到对应的工具实例，执行它。**在执行 `cancel_order` 前会先调用 Policy Checker 做业务规则检查**。

**它被谁调用**  
`app/agent/loop.py` 的 `run_agent_loop()`

**它调用了谁**  
- `TOOL_REGISTRY` — 查找工具
- `check_cancel_order(db, order_id, confirm)` — Policy Checker（仅 cancel_order 时）
- `tool.execute(db, **tool_args)` — 执行具体工具

**输入**  
`db`、`tool_name`（字符串）、`tool_args`（字典）

**输出**  
`ExecutionResult` 对象，包含三个字段：
| 字段 | 类型 | 说明 |
|------|------|------|
| `tool_result` | `ToolResult` | 工具执行结果（status + data + message） |
| `policy_passed` | `bool` 或 `None` | Policy 检查是否通过（仅 cancel_order 时有值） |
| `policy_reason` | `str` 或 `None` | Policy 检查的结果描述 |

**执行流程：**
```
1. 从 TOOL_REGISTRY 查找 tool_name 对应的工具
2. 如果找不到 → 返回错误 ExecutionResult
3. 如果是 cancel_order → 先跑 Policy Checker
   → 不通过 → 直接返回错误（不执行工具）
   → 通过 → 继续
4. 执行 tool.execute(db, **tool_args)
5. 包装为 ExecutionResult 返回
```

**关于 import 的细节：**
```python
from app.tools import user_tool, flight_tool, order_tool, refund_tool  # noqa: F401
```
这行代码看起来"没用到"这些 import，但其实**非常关键**：Python 在导入这些模块时，会执行模块底部的 `register_tool()` 调用，把工具注册到全局注册表里。没有这行，`TOOL_REGISTRY` 就是空的。

---

### 第 8 步：工具基础设施 — `app/tools/base.py`

**它负责什么**  
定义所有工具的**抽象基类**和**全局注册表**。相当于工具的"插槽标准"和"黄页"。

**它被谁调用**  
- 每个具体工具模块（如 `user_tool.py`）在定义工具时继承 `ToolBase`
- `executor.py` 在执行工具时从 `TOOL_REGISTRY` 查找
- `loop.py` 在构建系统提示词时从 `TOOL_DESCRIPTIONS` 读取工具列表

**它调用了谁**  
无 — 纯粹被调用。

**三个核心元素：**

| 元素 | 类型 | 作用 |
|------|------|------|
| `ToolResult` | Pydantic BaseModel | 所有工具的返回值必须用这个格式：`{status, data, message}` |
| `ToolBase` | ABC 抽象类 | 每个工具必须实现 `execute(db, **kwargs) → ToolResult` |
| `TOOL_REGISTRY` / `TOOL_DESCRIPTIONS` | 全局 dict | 工具名 → 工具实例 / 工具描述 |

**注册机制：**
```python
def register_tool(tool):
    TOOL_REGISTRY[tool.name] = tool        # 执行时查找
    TOOL_DESCRIPTIONS[tool.name] = tool.description  # 构建提示词时使用
```
每个工具模块在文件底部创建实例并调用 `register_tool()`，完成自注册。

---

### 第 9 步：具体工具 — 查询用户 (`app/tools/user_tool.py`)

**它负责什么**  
根据 `user_id` 查数据库，返回用户的基本信息。

**它被谁调用**  
- `executor.py` → 当 LLM 说"调 get_user_info"时
- 也可以被 `POST /tools/call` 手动调用

**它调用了谁**  
数据库查询：`select(User).where(User.id == user_id)`

**输入**  
`user_id: str`

**输出**  
`ToolResult`，data 中包含 `{user_id, name, email}`  
如找不到用户则 `status="error"`

---

### 第 10 步：具体工具 — 查询订单 (`app/tools/order_tool.py`)

**它负责什么**  
根据 `order_id` 查数据库，返回订单的详细信息（属于谁、哪个航班、状态、金额、是否可退）。

**它被谁调用**  
- `executor.py` → 当 LLM 说"调 get_order_info"时

**它调用了谁**  
数据库查询：`select(Order).where(Order.id == order_id)`

**输入**  
`order_id: str`

**输出**  
`ToolResult`，data 中包含 `{order_id, user_id, flight_id, status, paid_amount, refundable}`

---

### 第 11 步：具体工具 — 查询航班 (`app/tools/flight_tool.py`)

**它负责什么**  
根据 `flight_id` 查数据库，返回航班的详细信息（航班号、起降地、起飞时间、状态）。

**它被谁调用**  
`executor.py` → 当 LLM 说"调 get_flight_info"时

**输入**  
`flight_id: str`

**输出**  
`ToolResult`，data 中包含 `{flight_id, flight_no, origin, destination, departure_time, status}`

---

### 第 12 步：具体工具 — 退款计算与取消订单 (`app/tools/refund_tool.py`)

**它负责什么**  
包含**两个工具**：`calculate_refund` 和 `cancel_order`。这是整个业务的核心，实现了"先算钱，再取消"的完整流程。

**它被谁调用**  
`executor.py`

**`calculate_refund` 工具：**

| 项目 | 内容 |
|------|------|
| 输入 | `order_id: str` |
| 输出 | `{order_id, paid_amount, refund_amount, refund_rate}` |
| 业务规则 | 全额退款（refund_rate=1.0），只有 active 状态的订单才能算退款 |

**`cancel_order` 工具：**

| 项目 | 内容 |
|------|------|
| 输入 | `order_id: str`, `confirm: bool`（必须为 true） |
| 输出 | `{order_id, new_status, refund_id, refund_amount}` |
| 做了什么 | 1) 校验 confirm=true 2) 查订单是否存在且状态为 active 3) 改订单状态为 "cancelled" 4) 创建 Refund 记录 5) 提交数据库 |

**关键细节：** `cancel_order` 在执行前会被 `executor.py` 拦截，先跑 `check_cancel_order()` Policy Checker，通过后才真正执行。

---

### 第 13 步：Policy Checker — `app/agent/policy_checker.py`

**它负责什么**  
在取消订单之前，检查**5 条业务规则**，任何一条不通过就不能取消。

**它被谁调用**  
`app/agent/executor.py` 的 `execute_tool()`，仅当 `tool_name == "cancel_order"` 时调用

**它调用了谁**  
数据库查询：查 Order、查 Flight

**输入**  
`db`、`order_id`、`confirm`

**输出**  
`PolicyResult`，包含 `passed: bool` 和 `reason: str`

**5 条业务规则（按检查顺序）：**

| # | 规则 | 不通过时的 reason |
|---|------|-------------------|
| 1 | `confirm` 必须为 `true` | "confirm 必须为 true" |
| 2 | 订单必须存在 | "订单 {order_id} 不存在" |
| 3 | 订单状态必须是 `active` | "订单状态为 {status}，不是 active" |
| 4 | 关联航班必须存在且状态为 `scheduled` | "航班状态为 {status}，不是 scheduled" |
| 5 | 订单必须标记为 `refundable=True` | "订单不可退款" |

**设计意图：** Policy Checker 独立于工具执行，属于"前置校验层"。这样业务规则变更时，只改这一个文件即可。

---

### 第 14 步：Trace 记录 — `app/agent/trace.py`

**它负责什么**  
记录一次 `/chat` 请求的**完整执行过程**——用户说了什么、每一步调了什么工具、Policy 检查结果、最终回答、是否失败。类似"黑匣子"。

**它被谁调用**  
- `app/api/chat.py` — 创建 TraceManager
- `app/agent/loop.py` — 记录每个 step、标记完成/失败

**它调用了谁**  
数据库操作：创建 Trace 和 TraceStep 记录

**输入**  
`db`（数据库会话）、`user_input`（用户原始消息）

**核心方法：**

| 方法 | 调用时机 | 做了什么 |
|------|----------|----------|
| `__init__` | API 层创建 TraceManager | 创建 Trace 对象（status="running"） |
| `save_trace()` | Agent 循环开始时 | 把 Trace 写入数据库 |
| `add_step(...)` | 每执行完一个工具 | 创建一条 TraceStep 记录 |
| `finish(answer, status)` | LLM 给出最终回答 | 设置 final_answer，状态改为 success |
| `fail(error_message)` | 执行出错 | 设置错误信息，状态改为 failed |

**TraceStep 记录了：** tool_name、tool_args、tool_result、policy_passed、policy_reason、error_message — 相当于每一步的完整快照。

---

### 第 15 步：数据库模型 — `app/storage/models.py`

**它负责什么**  
用 SQLAlchemy ORM 定义数据库中的**6 张表**的结构。Python 类 → 数据库表的映射。

**它被谁调用**  
所有需要访问数据库的模块（工具、Policy Checker、Trace、种子数据）

**它调用了谁**  
`app.storage.database.Base` — SQLAlchemy 的声明式基类

**6 张表：**

| 表名 | Python 类 | 主要字段 | 用途 |
|------|-----------|----------|------|
| `users` | `User` | id, name, email | 用户信息 |
| `flights` | `Flight` | id, flight_no, origin, destination, departure_time, status | 航班信息 |
| `orders` | `Order` | id, user_id, flight_id, status, paid_amount, refundable | 订单（关联用户和航班） |
| `refunds` | `Refund` | id, order_id, amount, status | 退款记录（关联订单） |
| `traces` | `Trace` | id, user_input, final_answer, status, created_at | 一次 /chat 请求的完整记录 |
| `trace_steps` | `TraceStep` | id, trace_id, step_index, tool_name, tool_args, tool_result, policy_* | 请求中的每一步操作 |

**表之间的关系：**
- `Order.user_id → User.id`（一个订单属于一个用户）
- `Order.flight_id → Flight.id`（一个订单关联一个航班）
- `Refund.order_id → Order.id`（一个退款属于一个订单）
- `TraceStep.trace_id → Trace.id`（一个 step 属于一次对话）

---

### 第 16 步：数据库引擎 — `app/storage/database.py`

**它负责什么**  
创建数据库引擎、管理连接、提供 FastAPI 依赖注入。

**它被谁调用**  
- `app/main.py` — `init_db()` / `close_db()`
- `app/api/chat.py` — `get_db()` 依赖注入
- 所有数据库模型通过 `Base` 继承

**它调用了谁**  
SQLAlchemy 异步引擎（`create_async_engine`）+ aiosqlite

**关键组件：**

| 组件 | 作用 |
|------|------|
| `engine` | 数据库引擎，连接 `data/evotoolagent.db`（SQLite） |
| `async_session` | 会话工厂，每次请求创建一个新的数据库会话 |
| `get_db()` | FastAPI 的 `Depends` 函数，自动在每个请求开始/结束时创建/关闭会话 |
| `init_db()` | 启动时建表（`Base.metadata.create_all`） |
| `close_db()` | 关闭时释放连接（`engine.dispose()`） |

**为什么用 SQLite + aiosqlite？** MVP 阶段不需要单独部署数据库，SQLite 的文件数据库 + 异步驱动是最简单可行的方案。

---

### 第 17 步：种子数据 — `app/storage/seed.py`

**它负责什么**  
在服务器启动时插入一份**固定的 mock 数据**，让 demo 能跑起来。**幂等设计**：如果数据已存在则跳过。

**它被谁调用**  
`app/main.py` 的 `lifespan()` 函数，在服务器启动时调用

**它插入了什么：**

| 数据 | ID | 关键信息 |
|------|-----|----------|
| 用户 | `user_001` | Alice, alice@example.com |
| 航班 | `flight_001` | MU001, Shanghai→Beijing, 2099-12-31 10:00 |
| 订单 | `order_001` | user_001 + flight_001, active, 1200元, 可退 |

**幂等逻辑：**
```python
existing = await db.execute(select(User).where(User.id == "user_001"))
if existing.scalar_one_or_none():
    return  # 数据已存在，跳过
```

---

## 二、完整请求流程图

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         scripts/run_demo.py                             │
│                    (HTTP 客户端，开发者手动运行)                           │
│                                                                         │
│   POST /chat  {"user_id":"user_001", "message":"我想取消 order_001..."} │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         app/main.py (FastAPI)                            │
│                                                                         │
│   ┌──────────────┐    启动时已执行：                                     │
│   │  POST /chat  │      init_db() → 建表                                │
│   │  路由分发     │      seed_database() → 写入 mock 数据                │
│   └──────┬───────┘                                                      │
└──────────┼──────────────────────────────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      app/api/chat.py                                     │
│                                                                         │
│   1. ChatRequest 被 Pydantic 自动校验 (app/schemas/chat.py)              │
│   2. 创建 TraceManager(db, user_input)                                   │
│   3. 调用 run_agent_loop(db, user_id, message, trace_mgr)               │
└──────────────────────────────────┬──────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     app/agent/loop.py                                    │
│                                                                         │
│   build_system_prompt()                                                 │
│     └─ 从 TOOL_DESCRIPTIONS 读取工具列表                                 │
│                                                                         │
│   ┌─────────────────────────────────────────┐                           │
│   │         AGENT 主循环 (最多5轮)             │                          │
│   │                                          │                          │
│   │  ① 构造 messages = [system, user]        │                          │
│   │  ② 调用 LLM ──────────────────────┐      │                          │
│   │  ③ 解析 LLM 回复 (JSON)           │      │                          │
│   │  ④ 判断 type:                     │      │                          │
│   │     ├─ final_answer → 结束循环     │      │                          │
│   │     └─ tool_call → 执行工具 ────┐ │      │                          │
│   │  ⑤ 把工具结果加入 messages       │ │      │                          │
│   │  ⑥ 回到②                        │ │      │                          │
│   └─────────────────────────────────┼─┼──────┘                          │
└─────────────────────────────────────┼─┼─────────────────────────────────┘
                                      │ │
                    ┌─────────────────┘ │
                    ▼                   ▼
┌──────────────────────┐  ┌──────────────────────────────┐
│  app/core/llm.py     │  │  app/agent/executor.py        │
│                      │  │                               │
│  chat_completion()   │  │  execute_tool(db, name, args) │
│  → OpenAI SDK 异步调用│  │    │                          │
│  → DeepSeek API      │  │    ├─ 查 TOOL_REGISTRY        │
│  → 返回文本           │  │    │                          │
└──────────────────────┘  │    ├─ 如果是 cancel_order     │
                          │    │    └→ check_cancel_order()│
                          │    │       (policy_checker.py) │
                          │    │       ├─ confirm=true?    │
                          │    │       ├─ order active?    │
                          │    │       ├─ flight scheduled?│
                          │    │       └─ refundable?      │
                          │    │                          │
                          │    └→ tool.execute(db, ...)   │
                          │         │                     │
                          │         ├─ get_user_info       │
                          │         ├─ get_order_info      │
                          │         ├─ get_flight_info     │
                          │         ├─ calculate_refund    │
                          │         └─ cancel_order        │
                          └─────────────┬─────────────────┘
                                        │
                                        ▼
                          ┌──────────────────────────────┐
                          │  app/tools/base.py            │
                          │  ToolBase / ToolResult        │
                          │  TOOL_REGISTRY 全局注册表      │
                          └──────────────┬───────────────┘
                                         │
                    ┌────────────────────┼────────────────────┐
                    │                    │                    │
                    ▼                    ▼                    ▼
          ┌──────────────┐   ┌──────────────┐    ┌──────────────────┐
          │ user_tool.py  │   │ order_tool.py│    │ flight_tool.py   │
          │ get_user_info │   │get_order_info│    │ get_flight_info  │
          └──────┬───────┘   └──────┬───────┘    └──────┬───────────┘
                 │                  │                    │
                 └──────────────────┼────────────────────┘
                                    │
                                    ▼
                    ┌───────────────────────────────┐
                    │  app/storage/models.py         │
                    │  User / Flight / Order         │
                    │  Refund / Trace / TraceStep    │
                    └───────────────┬───────────────┘
                                    │
                                    ▼
                    ┌───────────────────────────────┐
                    │  app/storage/database.py       │
                    │  SQLite + aiosqlite 异步引擎    │
                    └───────────────────────────────┘


  ┌─────────────────────────────────────────────────────────────────────┐
  │                      app/agent/trace.py                             │
  │  (贯穿全过程)                                                        │
  │                                                                     │
  │  Trace 表：一次 /chat → 一条记录                                     │
  │  TraceStep 表：每执行一个工具 → 一条记录                              │
  │  记录了：每一步的 tool_name, tool_args, tool_result,                 │
  │          policy_passed, error_message                               │
  └─────────────────────────────────────────────────────────────────────┘
```

---

## 三、一次典型请求的数据流（以 demo 为例）

用户输入："我想取消 order_001，请先帮我查一下能退多少钱，如果可以就取消。"

```
Step 0: 用户消息 → loop.py 构造 messages
        [system: "你是航空公司客服..."]
        [user: "当前用户 user_id 是 user_001。用户消息：我想取消 order_001..."]

Step 1: LLM 回复 → {"type": "tool_call", "tool_name": "get_order_info", "tool_args": {"order_id": "order_001"}}
        executor → order_tool.execute() → 数据库返回 order_001 信息
        trace 记录 step 1

Step 2: LLM 收到工具结果，分析后 → {"type": "tool_call", "tool_name": "calculate_refund", "tool_args": {"order_id": "order_001"}}
        executor → refund_tool.CalculateRefundTool.execute() → 退款 1200 元
        trace 记录 step 2

Step 3: LLM 收到退款结果，决定取消 → {"type": "tool_call", "tool_name": "cancel_order", "tool_args": {"order_id": "order_001", "confirm": true}}
        executor → 先跑 Policy Checker（5 条规则全部通过）
                → 执行 cancel_order：改 order.status="cancelled"，创建 Refund 记录
        trace 记录 step 3（含 policy_passed=true）

Step 4: LLM 收到成功结果 → {"type": "final_answer", "final_answer": "好的，您的订单 order_001 已成功取消，退款 1200 元将退回到您的账户。"}
        loop 退出，trace.finish()
```

---

## 四、补充说明

### TOOL_REGISTRY 是怎么被填充的？

这是一个**很关键但容易被忽略**的细节。工具注册不是通过显式调用，而是通过 **Python 的模块导入副作用**完成的：

```
1. executor.py 顶部写：
   from app.tools import user_tool, flight_tool, order_tool, refund_tool

2. Python 导入 user_tool 模块时，执行模块底部代码：
   get_user_info_tool = GetUserInfoTool()    # 实例化
   register_tool(get_user_info_tool)          # 注册到全局表

3. order_tool、flight_tool、refund_tool 同理

4. 当 run_agent_loop 调用 build_system_prompt() 时，
   TOOL_DESCRIPTIONS 已经有 5 个工具的描述了
```

### 为什么 LLM 回复格式是 JSON 而不是 function calling？

MVP 阶段直接用 JSON 格式引导 LLM，比正式的 function calling 更简单：
- 不需要处理 tool_call response 的特殊格式
- 对不同的 LLM 兼容性更好
- 缺点是 JSON 解析有时会失败，所以 `parse_llm_response` 有三层容错策略

### Policy Checker 为什么不在工具内部，而是单独抽取？

分离关注点：
- 工具（`refund_tool.py`）只管"怎么执行"（改状态、建退款记录）
- Policy Checker（`policy_checker.py`）只管"能不能执行"（业务规则校验）
- 调度器（`executor.py`）负责编排"先检查，再执行"

---

## 五、15 个自测问题

1. **服务器启动时，`lifespan` 函数做了什么？`seed_database` 为什么能安全地多次调用？**

2. **用户发了一条 `/chat` 请求，JSON 数据在变成 `ChatRequest` 对象之前经过了谁的校验？**

3. **`app/api/chat.py` 的 `chat()` 函数中，`db: AsyncSession = Depends(get_db)` 这行是什么意思？`Depends` 做了什么？**

4. **`run_agent_loop` 的 `messages` 列表最初包含哪两条消息？系统提示词告诉了 LLM 哪些信息？**

5. **LLM 返回的 JSON 如果有 markdown 代码块包裹（```json ... ```），`parse_llm_response` 是怎么处理的？如果三次策略都失败会发生什么？**

6. **Agent 主循环最多执行几轮？这个限制在哪里配置？如果 LLM 一直要调工具、不给 final_answer，会发生什么？**

7. **`chat_completion` 函数的 `temperature=0.1` 意味着什么？为什么这个项目用低温而不是高温？**

8. **`execute_tool` 中，为什么 `cancel_order` 要在执行前单独调用 `check_cancel_order`？其他工具（如 `get_order_info`）为什么不检查？**

9. **`TOOL_REGISTRY` 和 `TOOL_DESCRIPTIONS` 分别在哪里被用到？它们是在什么时候被填充的？如果注释掉 `executor.py` 的 tool import 行会发生什么？**

10. **`Policy Checker` 检查了哪 5 条规则？如果订单的关联航班状态是 `cancelled`，Policy Checker 会返回什么？**

11. **`CalculateRefundTool` 和 `CancelOrderTool` 都计算了退款金额。这两个计算的逻辑一样吗？退款金额从哪里来？**

12. **`CancelOrderTool.execute()` 中创建了 `Refund` 记录并提交了数据库。如果 `db.commit()` 之后服务器崩溃，订单状态会是什么？Refund 记录会存在吗？**

13. **`TraceManager` 的 `save_trace` 和 `add_step` 分别在什么时候调用？为什么 `save_trace` 需要在循环开始前调用？**

14. **数据库用的是 SQLite，为什么还要用异步引擎（`aiosqlite`）？同步 SQLite 在这个项目里能用吗？**

15. **整个请求流程中，有哪些地方可能抛出异常？每个异常最终会被谁捕获？用户会看到什么错误信息？**

---

## 六、自测问题参考答案

### 1. 服务器启动时，`lifespan` 函数做了什么？`seed_database` 为什么能安全地多次调用？

**`lifespan` 做了三件事：**

1. 调用 `init_db()` — 执行 `Base.metadata.create_all`，如果数据库表不存在则创建（已存在则跳过）
2. 调用 `seed_database(db)` — 向数据库写入 mock 数据
3. `yield` — 交出控制权让服务器接收请求；服务器关闭后执行 `close_db()` 释放连接

**`seed_database` 安全多次调用的原因：**

```python
existing = await db.execute(select(User).where(User.id == "user_001"))
if existing.scalar_one_or_none():
    return  # 数据已存在，直接返回，不做任何操作
```

它在插入前先查询 `user_001` 是否已存在。如果存在说明已经 seed 过，直接 `return`。这就是"幂等"设计 — 无论调用多少次，结果都一样，数据库里只有一份数据。

---

### 2. 用户发了一条 `/chat` 请求，JSON 数据在变成 `ChatRequest` 对象之前经过了谁的校验？

经过了 **Pydantic（FastAPI 内置）** 的校验。

流程：
```
HTTP POST body (JSON 字符串)
  → FastAPI 自动解析 JSON
  → 根据路由函数签名中的类型提示 ChatRequest，调用 Pydantic 校验
  → ChatRequest 定义：user_id: str, message: str
```

如果请求体缺少 `user_id` 或 `message`，或者类型不对（比如传了 `user_id: 123`），Pydantic 会直接返回 **422 Unprocessable Entity** 错误，请求根本不会进入 `chat()` 函数体。

这是 FastAPI 的核心机制：函数签名里写 `req: ChatRequest`，框架自动完成反序列化和校验。

---

### 3. `app/api/chat.py` 的 `chat()` 函数中，`db: AsyncSession = Depends(get_db)` 这行是什么意思？`Depends` 做了什么？

这是 FastAPI 的**依赖注入（Dependency Injection）** 机制。

**`Depends(get_db)` 的执行过程：**

```
1. FastAPI 收到请求
2. 看到参数 db 标注了 Depends(get_db)
3. 调用 get_db() → 得到一个 async generator
4. 执行 async with async_session() as session → 创建一个新的数据库会话
5. yield session → 把这个 session 传给 chat() 函数的 db 参数
6. chat() 函数执行完（或抛异常）后，generator 继续执行 yield 后面的清理代码
7. 会话自动关闭，连接归还连接池
```

**为什么这样做？**
- 每个请求自动获得一个独立的数据库会话，互不干扰
- 请求结束后自动释放，不会泄漏连接
- `chat()` 函数不需要知道怎么创建/销毁 session，只需声明"我需要一个 AsyncSession"

---

### 4. `run_agent_loop` 的 `messages` 列表最初包含哪两条消息？系统提示词告诉了 LLM 哪些信息？

**最初的两条消息：**

```python
messages = [
    {"role": "system", "content": build_system_prompt()},
    {"role": "user",   "content": f"当前用户 user_id 是 {user_id}。用户消息：{user_message}"},
]
```

**系统提示词告诉 LLM 的信息（`build_system_prompt()`）：**

| 类别 | 内容 |
|------|------|
| 角色定位 | "你是一个航空公司客服助手" |
| 可用工具 | 从 `TOOL_DESCRIPTIONS` 读取全部注册工具的名称和描述 |
| 输出格式（强制） | 必须输出 JSON：`{"type": "tool_call", ...}` 或 `{"type": "final_answer", ...}` |
| 格式约束 | 不要包含任何其他文字 |
| 业务规则 | 每次只能调一个工具；取消订单前必须先 `calculate_refund`；取消订单必须 `confirm: true`；最终回答用中文 |

**设计意图：** user 消息里嵌入了 `user_id`，这样 LLM 就知道当前在和哪个用户对话，调用工具时可以自动带上正确的 `user_id`。

---

### 5. LLM 返回的 JSON 如果有 markdown 代码块包裹，`parse_llm_response` 是怎么处理的？如果三次策略都失败会发生什么？

**三层容错策略（按顺序尝试）：**

```python
# 策略 1：直接解析
return json.loads(content)

# 策略 2：提取 ```json ... ``` 代码块
start = content.index("```json") + 7
end = content.index("```", start)
return json.loads(content[start:end].strip())

# 策略 3：提取第一个 { 和最后一个 } 之间的内容
start = content.index("{")
end = content.rindex("}") + 1
return json.loads(content[start:end])
```

**如果三次都失败：**

```python
if not parsed:
    # 给 LLM 一次重试机会
    messages.append({"role": "user", "content": "你的回复不是合法 JSON，请严格按照格式重新输出。"})
    llm_output = await chat_completion(messages)
    parsed = parse_llm_response(llm_output)

# 重试也失败
if not parsed:
    error_msg = "助手内部错误：无法生成合法 JSON 回复。"
    await trace_manager.fail(error_msg)
    return error_msg
```

用户最终会收到 `"助手内部错误：无法生成合法 JSON 回复。"`，trace 状态为 `failed`。

---

### 6. Agent 主循环最多执行几轮？这个限制在哪里配置？如果 LLM 一直要调工具、不给 final_answer，会发生什么？

**最多执行 `MAX_AGENT_STEPS` 轮**，默认值为 **5**。

配置位置：[app/core/config.py](app/core/config.py)
```python
MAX_AGENT_STEPS: int = 5
```

可以通过 `.env` 文件修改：`MAX_AGENT_STEPS=10`

**循环耗尽后发生的事情：**

```python
for step in range(settings.MAX_AGENT_STEPS):
    # ... LLM 调用 + 工具执行 ...

# 循环结束（5 轮还没得到 final_answer）
error_msg = "助手未能完成您的请求（达到最大执行步数），请稍后重试。"
await trace_manager.fail(error_msg)
return error_msg
```

这是一个**安全阀**，防止 LLM 陷入死循环（比如反复调同一个工具）消耗大量 API 费用。

---

### 7. `chat_completion` 函数的 `temperature=0.1` 意味着什么？为什么这个项目用低温而不是高温？

**`temperature=0.1` 的含义：**

Temperature 控制 LLM 输出的**随机性/创造性**。范围通常 0~2：
- `0` → 完全确定，每次输出一模一样（选概率最高的 token）
- `0.1` → 极低随机性，输出非常稳定
- `1.0` → 正常随机性
- `2.0` → 高度随机，天马行空

**这个项目为什么用 0.1：**

1. **需要稳定的 JSON 格式** — 高温会导致 LLM 在 JSON 前后加废话、忘加引号、键名拼错，解析失败率大增
2. **不需要创意** — 这是一个客服助手，不是写诗/写小说。调哪个工具、怎么回复都是确定性的任务
3. **一致性** — 相同的用户输入应该触发相同的工具调用链，方便调试和测试

---

### 8. `execute_tool` 中，为什么 `cancel_order` 要在执行前单独调用 `check_cancel_order`？其他工具（如 `get_order_info`）为什么不检查？

**设计原因：`cancel_order` 是写操作，有破坏性，需要前置校验。**

| 工具 | 类型 | 是否需要 Policy Check | 原因 |
|------|------|----------------------|------|
| `get_user_info` | 只读查询 | 不需要 | 查不到就返回 error，无副作用 |
| `get_order_info` | 只读查询 | 不需要 | 同上 |
| `get_flight_info` | 只读查询 | 不需要 | 同上 |
| `calculate_refund` | 只读查询 | 不需要 | 只做计算，不改数据 |
| `cancel_order` | **写操作** | **需要** | 会改订单状态、创建退款记录 — 不可逆 |

**Policy Checker 检查的 5 条规则（读操作工具不需要这些）：**
- confirm 是否为 true
- 订单是否存在且为 active
- 航班是否存在且为 scheduled
- 订单是否可退款
- 金额是否为非负

这是**读写分离**的体现：读操作不需要审批，写操作必须"过安检"。

---

### 9. `TOOL_REGISTRY` 和 `TOOL_DESCRIPTIONS` 分别在哪里被用到？它们是在什么时候被填充的？如果注释掉 `executor.py` 的 tool import 行会发生什么？

**使用位置：**

| 注册表 | 使用者 | 用途 |
|--------|--------|------|
| `TOOL_REGISTRY` | `executor.py` 的 `execute_tool()` | 根据 `tool_name` 查找工具实例，调用 `tool.execute()` |
| `TOOL_DESCRIPTIONS` | `loop.py` 的 `build_system_prompt()` | 构建系统提示词，告诉 LLM 有哪些工具可用 |

**填充时机：Python 模块导入时（import 副作用）**

具体流程：
```
1. executor.py 被导入时执行：
   from app.tools import user_tool, flight_tool, order_tool, refund_tool

2. Python 解释器依次导入这四个模块，每个模块底部都有：
   xxx_tool = XxxTool()         # 创建工具实例
   register_tool(xxx_tool)      # 注册到全局 dict

3. 导入完成时，TOOL_REGISTRY 和 TOOL_DESCRIPTIONS 已被填满
```

**如果注释掉那行 import：**
- `TOOL_REGISTRY` 是空的 `{}`
- 任何 `execute_tool(db, "get_order_info", ...)` 都会返回 `"未知工具: get_order_info"`
- `build_system_prompt()` 中的工具列表为空，LLM 不知道能调什么工具
- **整个系统瘫痪** — Agent 无法调用任何工具

---

### 10. Policy Checker 检查了哪 5 条规则？如果订单的关联航班状态是 `cancelled`，Policy Checker 会返回什么？

**5 条规则（按代码中的检查顺序）：**

| # | 规则 | 不通过时的 reason |
|---|------|-------------------|
| 1 | `confirm` 必须为 `true` | `"confirm 必须为 true"` |
| 2 | 订单必须存在 | `"订单 {order_id} 不存在"` |
| 3 | 订单状态必须是 `active` | `"订单状态为 {status}，不是 active"` |
| 4 | 订单关联的航班必须存在且状态为 `scheduled` | `"航班状态为 {status}，不是 scheduled"` |
| 5 | 订单的 `refundable` 字段必须为 `True` | `"订单不可退款"` |
| — | 退款金额不能为负数 | `"退款金额 {paid_amount} 不能为负数"` |

**如果航班状态是 `cancelled`：**

Policy Checker 会在**规则 4** 处拦截，返回：
```python
PolicyResult(passed=False, reason="航班状态为 cancelled，不是 scheduled")
```

Executor 收到这个结果后：
```python
return ExecutionResult(
    ToolResult(status="error", message=f"Policy 检查失败: 航班状态为 cancelled，不是 scheduled"),
    policy_passed=False,
    policy_reason="航班状态为 cancelled，不是 scheduled",
)
```

工具不会被执行，订单状态不会被修改，数据库不变。

---

### 11. `CalculateRefundTool` 和 `CancelOrderTool` 都计算了退款金额。这两个计算的逻辑一样吗？退款金额从哪里来？

**逻辑完全一样，都是：**

```python
refund_amount = order.paid_amount  # 1200.0
```

**退款金额的来源：** 订单的 `paid_amount` 字段（用户实际支付的金额）。

**MVP 阶段的退款规则非常简单：全额退款（refund_rate = 1.0）。**

代码中体现：
- `CalculateRefundTool`：`refund_rate=1.0`，`refund_amount = order.paid_amount`
- `CancelOrderTool`：`refund_amount = order.paid_amount`（实际退款时再次读取）

**为什么两个地方都要算？** 它们服务于不同的阶段：
- `CalculateRefundTool` → 用户问"能退多少？"时，告诉用户退款金额（信息查询）
- `CancelOrderTool` → 真正执行取消时，用同样的金额创建 Refund 记录（实际操作）

---

### 12. `CancelOrderTool.execute()` 中创建了 `Refund` 记录并提交了数据库。如果 `db.commit()` 之后服务器崩溃，订单状态会是什么？Refund 记录会存在吗？

**会存在。订单状态是 `cancelled`，Refund 记录已持久化。**

原因分析：

```python
order.status = "cancelled"
refund = Refund(order_id=order.id, amount=refund_amount, status="completed")
db.add(refund)
await db.commit()  # ← 这一行已经把数据写入磁盘（SQLite 文件）
# 如果这里崩溃 ↓
await db.refresh(refund)  # ← 这行是从数据库重新读取，用于获取自动生成的 id
```

`db.commit()` 是一个**原子操作**，它将事务中的所有修改（改 order.status + 插入 refund）一次性写入 SQLite 文件。SQLite 保证：要么全部写入，要么全部不写入。

- `commit()` 成功 → 数据已在磁盘上 → 崩溃不丢失
- `commit()` 进行中崩溃 → SQLite 的 WAL/journal 机制保证数据库不会损坏，事务回滚

**唯一丢失的是**：`db.refresh(refund)` 没执行，所以 refund 的 `id` 字段可能不是最新值——但这只是 Python 内存中的对象状态，不影晌数据库中已持久化的数据。

---

### 13. `TraceManager` 的 `save_trace` 和 `add_step` 分别在什么时候调用？为什么 `save_trace` 需要在循环开始前调用？

**调用时机：**

| 方法 | 调用位置 | 调用时机 |
|------|----------|----------|
| `__init__` | `app/api/chat.py` | 创建 TraceManager 时（还没写数据库） |
| `save_trace()` | `app/agent/loop.py` 循环开始前 | 第一次写入数据库，获取 `trace.id` |
| `add_step(...)` | `app/agent/loop.py` 每个工具执行后 | 记录每一步 |
| `finish(...)` | `app/agent/loop.py` LLM 给出 final_answer 后 | 标记成功 |
| `fail(...)` | `app/agent/loop.py` 出错时 | 标记失败 |

**`save_trace` 必须在循环开始前调用的原因：**

```python
async def save_trace(self):
    self.db.add(self.trace)
    await self.db.commit()
    await self.db.refresh(self.trace)  # ← commit 后才有 trace.id
```

`Trace.id` 是由数据库自动生成的（`default=gen_id`）。只有 `commit()` 之后，SQLAlchemy 才能拿到数据库分配的 ID。而 `add_step` 创建 `TraceStep` 时需要 `self.trace.id` 作为外键：

```python
step = TraceStep(trace_id=self.trace.id, ...)  # 需要 trace.id
```

所以顺序是：先 `save_trace()` 拿到 ID，再 `add_step()` 才能关联到这条 trace。

---

### 14. 数据库用的是 SQLite，为什么还要用异步引擎（`aiosqlite`）？同步 SQLite 在这个项目里能用吗？

**为什么用 aiosqlite + create_async_engine：**

FastAPI 是**异步框架**，路由处理函数都是 `async def`。如果在 `async def` 中调用同步阻塞的 SQLite 操作：

```python
async def chat(...):
    result = db.execute(...)  # 如果是同步操作，会阻塞整个事件循环！
```

当一个请求在等数据库时，**所有其他请求都会被卡住**。这在生产环境不可接受。

异步引擎（`aiosqlite`）允许数据库在等待 I/O 时释放控制权给事件循环，其他请求可以继续处理。

**同步 SQLite 能用吗？**

技术上可以，但会严重降低并发性能。换成同步引擎后：
- FastAPI 会把同步 DB 操作丢到线程池执行（`run_in_executor`）
- 但 SQLite 本身不支持并发写，多个请求同时写会报 `database is locked`
- 异步引擎至少保证了在同一个 asyncio 事件循环中 I/O 不互相阻塞

结论：**MVP 可以跑同步，但不应该**。异步是正确选择。

---

### 15. 整个请求流程中，有哪些地方可能抛出异常？每个异常最终会被谁捕获？用户会看到什么错误信息？

| 异常位置 | 可能原因 | 被谁捕获 | 用户看到的内容 |
|----------|----------|----------|---------------|
| `app/core/llm.py` — `chat_completion()` | LLM API 超时、密钥无效、网络不通 | `loop.py` 不捕获 → 向上抛到 `chat.py` | `"系统错误: <具体错误>"` |
| `app/agent/loop.py` — `parse_llm_response()` | LLM 返回非法 JSON（重试后仍失败） | `loop.py` 自身处理 | `"助手内部错误：无法生成合法 JSON 回复。"` |
| `app/agent/loop.py` — `execute_tool()` 返回未知工具 | LLM 编造了一个不存在的工具名 | `loop.py` 自身处理（将错误结果加入 messages） | LLM 看到错误后会尝试换个工具或给出 final_answer |
| `app/agent/executor.py` — Policy Checker 不通过 | 订单不可退、航班已取消等 | `executor.py` 自身处理 | LLM 看到 Policy 失败原因后转告用户（如 "您的订单不可退款"） |
| `app/tools/*.py` — 工具内部数据库查询 | 数据库文件损坏、磁盘满 | 向上抛 → `loop.py` 不捕获 → `chat.py` | `"系统错误: <具体错误>"` |
| `app/agent/loop.py` — 达到最大步数 | LLM 反复调工具不给 final_answer | `loop.py` 自身处理 | `"助手未能完成您的请求（达到最大执行步数），请稍后重试。"` |
| `app/api/chat.py` — 任何未预料的异常 | 上述任何未捕获的异常 | `chat.py` 的 `except Exception as e` | `"系统错误: <具体错误>"` + trace status = `failed` |

**最终的兜底机制在 `app/api/chat.py`：**

```python
try:
    answer = await run_agent_loop(db, req.user_id, req.message, trace_mgr)
    status = trace_mgr.trace.status
except Exception as e:
    answer = f"系统错误: {str(e)}"
    status = "failed"
    await trace_mgr.fail(answer)
```

所有未处理的异常最终都会到这里，用户至少能看到一条错误消息而不是 500 Internal Server Error。Trace 也会被标记为 `failed` 方便排查。
