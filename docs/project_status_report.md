# 项目现状报告

## 1. 项目一句话总结

**EvoToolAgent V2.0** 是一个航空客服 Tool-use Agent，支持订单查询、换座、退票取消等业务功能。核心问题是：系统没有小聊（smalltalk）fallback 机制，导致"你好""介绍一下你自己""谢谢"等普通对话会走到路由器 fallback 分支，返回"请问您想查询哪个订单？"；且 pending_action 在多轮对话中不会被清理，使得后续确认消息触发"请求已过期"。

---

## 2. 技术栈

| 层次 | 技术 |
|------|------|
| Web 框架 | FastAPI |
| LLM API | OpenAI-compatible（当前用 DeepSeek `deepseek-chat`） |
| 数据库 | SQLite + SQLAlchemy (async/aiosqlite) |
| 内存 / 长期记忆 | Mem0（可选），session store 用内存 dict `_SESSIONS` |
| 缓存 / Redis | **无** |
| 前端 | 静态 HTML + vanilla JS（`app/static/`） |
| 其他 | Pydantic v2, Pydantic-Settings |

**注意**：当前没有持久化 session 存储（仅内存 dict），服务重启后所有会话丢失。

---

## 3. 启动方式

```bash
cd EvoToolAgent
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

或者直接：
```bash
python -m app.main
```

主要入口文件：[app/main.py](../EvoToolAgent/app/main.py)

---

## 4. 核心目录结构

```
EvoToolAgent/
├── app/
│   ├── main.py                         # FastAPI 入口
│   ├── api/
│   │   ├── chat.py                     # POST /chat 接口
│   │   ├── tools.py                    # 工具列表接口
│   │   └── traces.py                   # trace 日志接口
│   ├── agent/
│   │   ├── airline_runtime.py          # ★ 核心 Runtime（session、dispatch、answer生成）
│   │   ├── input_normalizer.py         # ★ 输入归一化 → 结构化意图
│   │   ├── intent_router.py            # ★ 意图路由决策树
│   │   ├── loop.py                     # Agent 主循环（LLM tool-calling loop）
│   │   ├── executor.py                 # 工具执行器 + Policy 门禁
│   │   ├── policy_checker.py           # 业务规则校验（取消/换座 policy）
│   │   ├── seat_change_workflow.py     # ★ 换座确定状态机 → pending 创建/过期
│   │   ├── order_resolver.py           # 订单引用解析（多优先级）
│   │   ├── scenario_planner.py         # LLM 场景规划
│   │   ├── simple_executor.py          # 简单查询 fast path（跳过 LLM）
│   │   ├── tool_router.py              # task_type × intent 工具映射
│   │   ├── workflow_executor.py        # 只读工具预执行
│   │   ├── workflow_planner.py         # 工作流规划
│   │   ├── workflow_router.py          # keyword fallback 工作流路由
│   │   ├── response_postprocessor.py   # 响应后处理
│   │   ├── verifier.py                 # 验证器
│   │   └── trace.py                    # Trace 记录管理
│   ├── core/
│   │   ├── config.py                   # Settings（LLM URL/Key/Model）
│   │   └── llm.py                      # OpenAI-compatible LLM 客户端
│   ├── schemas/
│   │   ├── chat.py                     # ChatRequest / ChatResponse Pydantic 模型
│   │   ├── tool.py                     # 工具 schema
│   │   └── trace.py                    # trace schema
│   ├── storage/
│   │   ├── database.py                 # SQLAlchemy async engine + session
│   │   ├── models.py                   # ORM 模型（User/Order/Flight/Seat/Trace等）
│   │   └── seed.py                     # 数据库种子数据
│   ├── tools/
│   │   ├── base.py                     # ToolBase 抽象类 + TOOL_REGISTRY
│   │   ├── order_tool.py               # get_order_info
│   │   ├── flight_tool.py              # get_flight_info
│   │   ├── seat_tool.py                # get_seat_map + change_seat
│   │   ├── refund_tool.py              # calculate_refund + cancel_order
│   │   └── user_tool.py                # 用户查询工具
│   ├── knowledge/
│   │   └── policy_retriever.py         # 业务政策检索
│   ├── memory/
│   │   └── mem0_adapter.py             # Mem0 长期记忆适配器
│   ├── sop/                            # SOP 生成 & 检索
│   └── static/                         # 前端聊天界面
├── scripts/                            # 评测/数据生成/演示脚本
├── data/                               # 评测数据 + SQLite DB
└── docs/                               # 项目文档
```

### 关键文件定位

| 功能 | 文件 | 函数/类 |
|------|------|---------|
| API 路由 | [app/api/chat.py](../EvoToolAgent/app/api/chat.py) | `chat()` |
| Agent 主 Runtime | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | `AirlineCustomerServiceRuntime.handle_message()` |
| Agent 主循环 | [app/agent/loop.py](../EvoToolAgent/app/agent/loop.py) | `run_agent_loop()` |
| 输入归一化 | [app/agent/input_normalizer.py](../EvoToolAgent/app/agent/input_normalizer.py) | `normalize_user_input()` |
| 意图路由 | [app/agent/intent_router.py](../EvoToolAgent/app/agent/intent_router.py) | `route_intent()` |
| 工具执行 | [app/agent/executor.py](../EvoToolAgent/app/agent/executor.py) | `execute_tool()` |
| Policy 校验 | [app/agent/policy_checker.py](../EvoToolAgent/app/agent/policy_checker.py) | `check_cancel_order()`, `check_change_seat()` |
| Pending 状态机 | [app/agent/seat_change_workflow.py](../EvoToolAgent/app/agent/seat_change_workflow.py) | `prepare_seat_change()`, `execute_pending_seat_change()`, `is_pending_action_expired()` |
| 订单解析 | [app/agent/order_resolver.py](../EvoToolAgent/app/agent/order_resolver.py) | `resolve_order_reference()` |
| 场景规划 | [app/agent/scenario_planner.py](../EvoToolAgent/app/agent/scenario_planner.py) | `plan_scenario()` |
| Session 状态 | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | `_get_or_create_session()` (line 45) — 内存 dict `_SESSIONS` |
| Answer 生成 | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | `_generate_answer()` (line 1144) |
| LLM 客户端 | [app/core/llm.py](../EvoToolAgent/app/core/llm.py) | `chat_completion()`, `chat_completion_with_usage()` |
| 数据模型 | [app/storage/models.py](../EvoToolAgent/app/storage/models.py) | `Order`, `Flight`, `Seat`, `FlightSeat`, `Trace` 等 |

---

## 5. 当前请求处理流程

```
用户输入 "你好"
│
▼
POST /chat ───────────────────────────────────────────────── app/api/chat.py:12 chat()
│
▼
AirlineCustomerServiceRuntime.handle_message() ────── app/agent/airline_runtime.py:165
│
├─ _get_or_create_session() ─────────────────────── app/agent/airline_runtime.py:45
│   └─ 创建/读取内存 dict _SESSIONS[sid]，turn += 1
│
├─ _build_scratchpad_context() ─────────────────── app/agent/airline_runtime.py:76
│   └─ 从 session 提取 last_order_id, last_workflow, pending_action 等
│
├─ _build_merged_context() ─────────────────────── app/agent/airline_runtime.py:98
│   └─ 合并 scratchpad + Mem0，session 优先级 > Mem0
│
├─ normalize_user_input() ──────────────────────── app/agent/input_normalizer.py:78
│   ├─ 提取 order_id、target_seat
│   ├─ 检测 is_fee_question, is_policy_question, is_execution_request
│   ├─ 检测 is_confirmation, is_pure_confirmation
│   ├─ 检测 detected_domain（seat/refund/order/flight/unknown）
│   ├─ 检测 action_type（fee_inquiry/status_query/execute_request/confirmation/unknown）
│   └─ 返回 normalized dict
│
├─ route_intent(normalized, session, merged_context) ─ app/agent/intent_router.py:32
│   │
│   ├─ Route 0: is_pure_confirmation? → 检查 pending_action
│   │   ├─ 有 pending + 未过期 → _route_pending_action → 执行
│   │   ├─ 有 pending + 已过期 → "之前的操作已过期，请重新确认您要执行的操作。" ← BUG
│   │   └─ 无 pending → "请问您想执行什么操作？目前没有等待确认的操作。"
│   │
│   ├─ Route 1: unsupported? → _route_unsupported
│   ├─ Route 2: fee/policy question? → _route_knowledge_policy
│   ├─ Route 3: status_query? → _route_simple_rule
│   ├─ Route 4a: ambiguous seat reference? → clarification
│   ├─ Route 4b: explicit execution request? → _route_action_prepare（创建 pending）
│   ├─ Route 5: possibility/preference? → _route_policy_tool_answer
│   ├─ Route 6: followup? → policy/simple
│   ├─ Route 7: complex multi-goal? → _route_scenario_agent
│   │
│   └─ Route 8 (fallback): ─────────────────────────────── ← "你好" 走到这里
│       ├─ effective_order_id 存在 → _route_scenario_agent
│       └─ effective_order_id 为 None → "请问您想查询哪个订单？" ← BUG
│
├─ _dispatch(message, normalized, route, session, ...) ─ app/agent/airline_runtime.py:475
│   └─ 根据 route["route"] 分发到不同处理函数:
│       ├─ "clarification" → 直接用 fixed_answer（不做 LLM 调用）
│       ├─ "unsupported" → 返回固定回复
│       ├─ "pending_action" → _dispatch_pending_action
│       ├─ "knowledge_policy" → _dispatch_knowledge_policy
│       ├─ "simple_rule" → _dispatch_simple_rule
│       ├─ "policy_tool_answer" → _dispatch_policy_tool_answer
│       ├─ "action_prepare" → _dispatch_action_prepare
│       └─ "scenario_agent" → _dispatch_scenario_agent
│
├─ LLM answer 生成 ───────────────────────── _generate_answer() (line 1144)
│   └─ 仅在部分 dispatch 分支中调用（非 clarification）
│
├─ _update_scratchpad() ─────────────────── app/agent/airline_runtime.py:320
│   └─ 把 result 写回 session（但不会清理 non-result 的 pending）
│
└─ 返回 ChatResponse ────────────────────── app/api/chat.py:60
```

---

## 6. 已实现功能

| 模块 | 状态 | 说明 |
|------|------|------|
| 普通对话能力 | **缺失** | 无 smalltalk/chitchat fallback，"你好""谢谢"走 Route 8 fallback |
| 业务意图识别 | 已实现 | `input_normalizer.py` + `intent_router.py` 规则引擎，支持 seat/refund/order 多域 |
| 换座流程 | 已实现 | `seat_change_workflow.py`：prepare → waiting_confirmation → executing → verified_success/failed |
| 取消流程 | 已实现 | `airline_runtime.py:_dispatch_pending_action` + `_dispatch_action_prepare` 中的 cancel_order 路径 |
| Pending 确认逻辑 | 已实现 | `intent_router.py` Route 0 纯确认检测 + `seat_change_workflow.py` 执行 |
| Pending 过期逻辑 | 部分实现 | `seat_change_workflow.py:is_pending_action_expired()` 按 user turn 计，但清理逻辑不完整 |
| 工具调用 | 已实现 | `executor.py` + 5 个工具（get_order_info, get_flight_info, get_seat_map, change_seat, calculate_refund, cancel_order） |
| Trace / 日志 | 已实现 | `trace.py` TraceManager + SQLite trace 表 |
| 数据持久化 | 部分实现 | 业务数据（订单/航班等）持久化到 SQLite；session 仅内存 dict，**重启丢失** |
| Policy 检查 | 已实现 | `policy_checker.py` 取消订单 5 条规则 + 换座 6 条规则 |
| Mem0 长期记忆 | 部分实现 | `mem0_adapter.py`，有适配但当前 provider_mode 标记为 "unavailable" |
| SOP 检索 | 部分实现 | `sop/` 模块可生成和检索 SOP |
| 评测框架 | 已实现 | `eval/` 目录含 runner、scorer、metrics 等 |

---

## 7. 当前 Bug 定位

### Bug 1：普通聊天不能正常回答

**触发输入**："你好"、"介绍一下你自己"、"谢谢"、"你能做什么"、"不用了" 等

**实际行为**：返回 `"请问您想查询哪个订单？可以提供订单号，如 order_001。"`

**根因**：
- `normalize_user_input("你好")` 返回 `action_type="unknown"`, `detected_domain="unknown"`
- `route_intent()` 中 Route 1~7 全部不匹配
- 走到 Route 8（fallback），因为 `effective_order_id` 为 None
- 调用 `_route_clarification("请问您想查询哪个订单？可以提供订单号，如 order_001。")`

**关键代码位置**：[app/agent/intent_router.py:174-176](../EvoToolAgent/app/agent/intent_router.py#L174-L176)

```python
# Route 8 fallback
if effective_order_id:
    return _route_scenario_agent(normalized, state, mem)
return _route_clarification("请问您想查询哪个订单？可以提供订单号，如 order_001。")
```

### Bug 2：多轮对话后 pending 过期

**触发输入**：在存在 pending_action 的情况下进行了 ≥3 轮非业务对话后，输入包含确认词的任何消息

**实际行为**：返回 `"之前的操作已过期，请重新确认您要执行的操作。"`

**根因**：
- 一旦创建 `pending_action`，它只在两个条件下被清理：
  1. 用户确认执行成功后（`change_seat` 或 `cancel_order` 成功）
  2. 用户明确拒绝（`"不换"/"算了"/"不用了"` 等）
- 普通聊天（"你好""谢谢"等）不会清理 `pending_action`
- 3 轮后 `current_turn - created_turn > 2`，触发过期
- 此后任何确认消息（甚至非确认但被误判的消息）都触发过期响应

**关键代码位置**：
1. 创建 pending 后不清除：[app/agent/airline_runtime.py:367-373](../EvoToolAgent/app/agent/airline_runtime.py#L367-L373)
2. 过期检查：[app/agent/intent_router.py:73-86](../EvoToolAgent/app/agent/intent_router.py#L73-L86)
3. expiration 判断：[app/agent/seat_change_workflow.py:207-211](../EvoToolAgent/app/agent/seat_change_workflow.py#L207-L211)

---

## 8. 关键代码位置

| 问题 | 文件 | 行号 | 函数 |
|------|------|------|------|
| Chat API 入口 | [app/api/chat.py](../EvoToolAgent/app/api/chat.py) | 12 | `chat()` |
| Runtime 总入口 | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 165 | `handle_message()` |
| 输入归一化 | [app/agent/input_normalizer.py](../EvoToolAgent/app/agent/input_normalizer.py) | 78 | `normalize_user_input()` |
| 纯确认检测 | [app/agent/input_normalizer.py](../EvoToolAgent/app/agent/input_normalizer.py) | 254 | `_detect_pure_confirmation()` |
| 意图路由入口 | [app/agent/intent_router.py](../EvoToolAgent/app/agent/intent_router.py) | 32 | `route_intent()` |
| **"请求已过期"消息** | [app/agent/intent_router.py](../EvoToolAgent/app/agent/intent_router.py) | 82 | `route_intent()` return dict |
| Route 8 fallback bug | [app/agent/intent_router.py](../EvoToolAgent/app/agent/intent_router.py) | 174-176 | `route_intent()` |
| Dispatch 分发 | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 475 | `_dispatch()` |
| Pending dispatch | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 552 | `_dispatch_pending_action()` |
| Pending 过期检查 (dispatch中) | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 605-611 | `_dispatch_pending_action()` |
| Pending 创建 | [app/agent/seat_change_workflow.py](../EvoToolAgent/app/agent/seat_change_workflow.py) | 74-89 | `prepare_seat_change()` |
| Pending 过期函数 | [app/agent/seat_change_workflow.py](../EvoToolAgent/app/agent/seat_change_workflow.py) | 207-211 | `is_pending_action_expired()` |
| Session 更新 pending 逻辑 | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 367-373 | `_update_scratchpad()` |
| Session 创建 | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 45 | `_get_or_create_session()` |
| Session state 结构 | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 48-61 | `_get_or_create_session()` |
| Answer prompt | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 144-155 | `ANSWER_SYSTEM` |
| LLM answer 生成 | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 1144 | `_generate_answer()` |

---

## 9. 关键代码片段

### 9.1 Chat 接口入口

```python
# app/api/chat.py:11-12
@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    result = await _runtime.handle_message(
        req.message,
        session_state={"session_id": req.session_id, "user_id": req.user_id},
    )
```

### 9.2 Runtime 主处理函数

```python
# app/agent/airline_runtime.py:165-208
async def handle_message(self, message, session_state=None):
    sid, session = _get_or_create_session(session_id, user_id)
    session["turn"] += 1
    # ...
    normalized = normalize_user_input(message, session, merged_context)
    route = route_intent(normalized, session, merged_context)
    result = await self._dispatch(message, normalized, route, session, initial_state_id, merged_context)
    self._update_scratchpad(session, normalized, route, result)
    # ...
```

### 9.3 Intent Router（关键：Route 8 fallback）

```python
# app/agent/intent_router.py:174-176
# Route 8 fallback
if effective_order_id:
    return _route_scenario_agent(normalized, state, mem)
return _route_clarification("请问您想查询哪个订单？可以提供订单号，如 order_001。")
```

### 9.4 "请求已过期" 消息所在位置（共3处）

```python
# (1) app/agent/intent_router.py:82 — Route 0: 纯确认 + pending 过期
"fixed_answer": "之前的操作已过期，请重新确认您要执行的操作。"

# (2) app/agent/airline_runtime.py:569 — seat_change pending 过期
answer = "之前的换座请求已过期，请重新提出换座请求。"

# (3) app/agent/airline_runtime.py:608 — cancel_order pending 过期
answer = "之前的取消请求已过期，请重新提出。"
```

### 9.5 Pending 过期判断逻辑

```python
# app/agent/intent_router.py:73-86 (Route 0 pure confirmation)
if is_pure_confirmation:
    if pending_action:
        created_turn = pending_action.get("created_turn", 0)
        current_turn = state.get("turn", 0)
        if created_turn and current_turn - created_turn > 2:  # 3轮过期
            return {
                "route": "clarification",
                "fixed_answer": "之前的操作已过期，请重新确认您要执行的操作。",
                "pending_action_expired": True,
                ...
            }
        return _route_pending_action(pending_action, state)

# app/agent/seat_change_workflow.py:207-211
def is_pending_action_expired(pending_action, current_user_turn):
    created = pending_action.get("created_user_turn", 0)
    expires = pending_action.get("expires_after_user_turns", 3)
    return current_user_turn - created > expires
```

### 9.6 Pending 状态结构

```python
# app/agent/seat_change_workflow.py:74-84（seat_change 的 pending 格式）
pending = {
    "action_name": "change_seat",
    "action": "change_seat",
    "order_id": order_id,
    "target_seat": target_seat,
    "current_seat": result["current_seat"],
    "status": "waiting_confirmation",
    "created_user_turn": current_user_turn,     # ← 过期计数字段
    "expires_after_user_turns": 3,               # ← 3 轮过期
    "source": "explicit_seat_change_request",
}

# 其他路径创建的 pending 格式略有不同：
# - _create_pending_action_for_cancel (airline_runtime.py:1130):
#   created_turn (不是 created_user_turn), expires_after_turns: 2
# - _dispatch_policy_tool_answer (airline_runtime.py:755):
#   created_turn, 没有 expires_after_turns 字段
# - _dispatch_scenario_agent (airline_runtime.py:996):
#   created_turn, 没有 expires_after_turns 字段
```

**注意**：pending 结构不一致！不同创建路径使用不同的字段名：
- `created_turn` vs `created_user_turn`
- `expires_after_turns` vs `expires_after_user_turns`
- 有些路径根本没有过期字段

### 9.7 Pending 创建逻辑（seat_change）

```python
# app/agent/seat_change_workflow.py:74-89
pending = {
    "action_name": "change_seat",
    "action": "change_seat",
    "order_id": order_id,
    "target_seat": target_seat,
    "current_seat": result["current_seat"],
    "status": "waiting_confirmation",
    "created_user_turn": current_user_turn,
    "expires_after_user_turns": 3,
    "source": "explicit_seat_change_request",
}
session_scratchpad["pending_action"] = pending
```

### 9.8 Session 更新逻辑 — pending 不会被普通对话清理

```python
# app/agent/airline_runtime.py:367-373
result_pending = result.get("pending_action")
if result_pending:
    session["pending_action"] = result_pending        # 只在 result 有 pending 时写入
    session["confirmation_state"] = "pending_action"
elif session.get("pending_action") is None:
    session["confirmation_state"] = "none"             # 只改 confirmation_state，不清 pending
# ↑ 关键：如果 session 已有 pending 且 result 没有新 pending，
#   旧的 pending_action 不会被清除！
```

### 9.9 普通闲聊 fallback — 不存在

项目中没有 smalltalk/chitchat/greeting 的处理逻辑。以下输入全部走到 Route 8 fallback：
- "你好" → "请问您想查询哪个订单？"
- "介绍一下你自己" → "请问您想查询哪个订单？"
- "你能做什么" → "请问您想查询哪个订单？"
- "谢谢" → "请问您想查询哪个订单？"
- "不用了" → 可能匹配 `_is_any_rejection` → "好的，不执行此操作。如有需要请重新告诉我。"

唯一例外："不用了" 如果恰好有 pending_action，会被拒绝关键词匹配处理。

---

## 10. 根因分析

### 根因 1：缺失 Intent 类型

`input_normalizer.py` 和 `intent_router.py` 都没有定义 **smalltalk/greeting/chitchat** 的 intent 类型。所有非业务输入都归为 `action_type="unknown"`，在路由中一路穿透到 fallback。

### 根因 2：Route 8 Fallback 过于激进

`intent_router.py` 的 Route 8 默认假设"用户一定是来查订单的"，所以任何未识别的输入都要求用户提供订单号。

### 根因 3：Pending 生命周期管理不完整

`_update_scratchpad()` 只会**写入**或**保留** pending_action，从不会因为新话题或普通聊天而**清理**它。Pending 只在以下情况清除：
- 执行成功（write_action_executed = True）
- dispatch 中检测到过期
- 用户明确拒绝（`"不换"/"算了"` 等）

普通聊天不会触发任何清除逻辑，导致 pending 在后台累积过期。

### 根因 4：Pending 字段不一致

不同创建路径使用不同字段名（`created_turn` vs `created_user_turn`），导致某些 pending 的过期检查可能误判或跳过。

---

## 11. 最小修复建议

### 方案 A（推荐）：在 Intent Router 中添加 `smalltalk` 路由

**只改 [app/agent/intent_router.py](../EvoToolAgent/app/agent/intent_router.py)**，不改其他文件。

1. **在 Route 8 fallback 之前插入 Route 7.5（smalltalk 路由）**：

   在 `route_intent()` 中，Route 8 之前加入：
   ```python
   # Route 7.5: smalltalk / greeting / chitchat → query_only
   if action_type == "unknown" and domain == "unknown" and not effective_order_id:
       # 增加 smalltalk 关键词检测
       if _is_smalltalk(normalized.get("raw_text", "")):
           return _route_scenario_agent(normalized, state, mem)
           # 或者走 knowledge_policy → 调用 LLM 生成自然回复
   ```

2. **同时修改 [app/agent/input_normalizer.py](../EvoToolAgent/app/agent/input_normalizer.py)**：

   在 `normalize_user_input()` 的 `action_type` 检测中增加 smalltalk/greeting 关键词：
   ```python
   _SMALLTALK_KW = ["你好", "您好", "嗨", "hello", "hi", "谢谢", "多谢", "感谢",
                    "介绍一下", "你是谁", "你能做什么", "能做什么", "你会什么",
                    "再见", "拜拜", "晚安", "早", "早上好", "晚上好"]
   
   if _match_any(msg, _SMALLTALK_KW) and not (
       _match_any(msg, _SEAT_KW + _REFUND_KW + ["订单", "order", "航班", "flight"])):
       action_type = "smalltalk"
   ```

3. **在 [app/agent/input_normalizer.py](../EvoToolAgent/app/agent/input_normalizer.py) 的 `_infer_intent_level()` 中**：

   ```python
   if action_type == "smalltalk":
       return "query_only"
   ```

4. **在 [app/agent/intent_router.py](../EvoToolAgent/app/agent/intent_router.py) 的 `route_intent()` 中**：

   在 Route 2 之后增加：
   ```python
   if action_type == "smalltalk":
       return _route_scenario_agent(normalized, state, mem)
   ```

   这样 `_dispatch_scenario_agent` 会调用 `plan_scenario` → LLM → `_generate_answer` 产生自然回复。

### 方案 B（更保守）：在 Dispatch 层加 smalltalk fallback

只改 [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) 的 `_dispatch()` 方法，在 `clarification` 分发前插入：

```python
# 在 _dispatch() 的 "if route_name == 'clarification':" 之前：
if route_name == "clarification" and normalized.get("action_type") == "unknown":
    # 检查是否是 smalltalk
    if _is_smalltalk(message):
        return await self._dispatch_smalltalk(message, session)
```

### 关于 Pending 过期清理的建议

1. **在 `_update_scratchpad()` 中加入过期自动清理**（[airline_runtime.py:367](../EvoToolAgent/app/agent/airline_runtime.py#L367)）：

   ```python
   # 在更新 pending 之前，先检查旧 pending 是否过期
   pending = session.get("pending_action")
   if pending:
       current_turn = session.get("turn", 0)
       created = pending.get("created_turn") or pending.get("created_user_turn", 0)
       expires = pending.get("expires_after_turns") or pending.get("expires_after_user_turns", 3)
       if created and current_turn - created > expires:
           session["pending_action"] = None
           session["confirmation_state"] = "none"
   ```

2. **统一 pending 字段名**：将所有创建路径统一为 `created_user_turn` + `expires_after_user_turns`。

3. **在非业务路由中清理过期 pending**：如果当前路由是 `smalltalk` 或 `unknown` 且 pending 已过期，自动清除。

### 关键设计原则

- **小聊 vs 业务分开**：smalltalk/greeting 不检查 pending，不创建 pending，不清除 pending（让 pending 独立到期）
- **Pending 过期只影响当前业务操作**：过期后自动清除，不阻塞后续新对话
- **只有明确业务确认才检查 pending**：`is_pure_confirmation` + `pending_action` 存在时才走 pending 过期检查
- **不需要增加复杂的 intent router**：当前关键词规则已经足够，只需增加一个 smalltalk 检测

---

## 12. 建议下一步让 AI 修改的文件清单

| 优先级 | 文件 | 修改内容 |
|--------|------|----------|
| **P0** | [app/agent/input_normalizer.py](../EvoToolAgent/app/agent/input_normalizer.py) | 增加 `_SMALLTALK_KW` 关键词和 smalltalk action_type 检测；在 `_infer_intent_level` 中增加 smalltalk 映射 |
| **P0** | [app/agent/intent_router.py](../EvoToolAgent/app/agent/intent_router.py) | 在 Route 2 之后增加 smalltalk → scenario_agent 路由；修改 Route 8 fallback 的默认消息 |
| **P1** | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 在 `_update_scratchpad()` (line 367) 中增加 pending 过期自动清理；统一 pending 字段名 |
| **P1** | [app/agent/seat_change_workflow.py](../EvoToolAgent/app/agent/seat_change_workflow.py) | 确认 pending 字段使用 `created_user_turn` / `expires_after_user_turns`（已正确） |
| **P2** | [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) | 统一所有 pending 创建路径的字段名（`_create_pending_action_for_cancel`、`_dispatch_policy_tool_answer`、`_dispatch_scenario_agent`） |
| **P2** | [app/core/llm.py](../EvoToolAgent/app/core/llm.py) | 可选：检查 DeepSeek API 是否需要更新 |

**最小变更集（只改 2 个文件即可让"你好"正常工作）**：
1. [app/agent/input_normalizer.py](../EvoToolAgent/app/agent/input_normalizer.py) — 增加 smalltalk 检测
2. [app/agent/intent_router.py](../EvoToolAgent/app/agent/intent_router.py) — 增加 smalltalk 路由

**再加 1 个文件即可修复 pending 过期污染问题**：
3. [app/agent/airline_runtime.py](../EvoToolAgent/app/agent/airline_runtime.py) — `_update_scratchpad()` 中自动清理过期 pending
