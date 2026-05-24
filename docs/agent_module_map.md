# app/agent 模块地图

> 生成日期: 2026-05-24
> 原则: 只读分析，不修改代码，不运行 eval。

---

## 1. 文件清单

| # | 文件 | 类别 | /chat 主链路 | 说明 |
|---|------|------|-------------|------|
| 1 | `__init__.py` | (空文件) | - | 包标记，无内容 |
| 2 | `airline_runtime.py` | **core runtime** | 入口 | 主编排器，整个 `/chat` 的调度中心 |
| 3 | `executor.py` | **core runtime** | 是 | 工具执行 + Policy 门禁 |
| 4 | `input_normalizer.py` | **core runtime** | 是 | 原始消息 → 结构化意图字典 |
| 5 | `intent_router.py` | **core runtime** | 是 | 路由决策树，决定走哪个 dispatch 分支 |
| 6 | `task_gateway.py` | **core runtime** | 是 | 确定性 gate，在 route_intent 之前抢先决策 |
| 7 | `pending_manager.py` | **core runtime** | 是 | pending_action 生命周期管理 |
| 8 | `order_resolver.py` | **core runtime** | 是 | 订单引用解析（优先级链） |
| 9 | `plan_executor.py` | **core runtime** | 是 | LLM plan 子目标确定性执行 |
| 10 | `policy_checker.py` | **core runtime** | 是 | 取消/换座前业务规则校验 |
| 11 | `scenario_planner.py` | **core runtime** | 是 | LLM 场景规划（或 regex fallback） |
| 12 | `seat_change_workflow.py` | **core runtime** | 是 | 确定性换座状态机 |
| 13 | `runtime_turn.py` | **core runtime** | 是 | 纯数据结构（RouteType, TurnIntent, RuntimeDecision） |
| 14 | `trace.py` | **core runtime** | 是 (也用于 eval) | Trace 记录到 DB |
| 15 | `loop.py` | **legacy eval path** | 否 | 旧 LLM 工具调用循环 |
| 16 | `response_postprocessor.py` | **legacy eval path** | 否 | 确认提示插入 |
| 17 | `verifier.py` | **legacy eval path** | 否 | 评测校验 |
| 18 | `workflow_router.py` | **legacy eval path** | 否 | 按 task_type/keyword 选 workflow |
| 19 | `workflow_planner.py` | **legacy eval path** | 否 | 构建工具执行计划 |
| 20 | `workflow_executor.py` | **legacy eval path** | 否 | 预执行只读工具 |
| 21 | `simple_executor.py` | **legacy eval path** | 否 | 快速路径执行器 |
| 22 | `tool_router.py` | **legacy eval path** | 否 | 按 task_type × intent_level 暴露工具 |

---

## 2. 逐个文件说明

### 2.1 `__init__.py`

- **职责**: 包标记
- **/chat 主链路**: 否
- **类别**: 空文件
- **被 import**: (无需 import)
- **主要符号**: 无

---

### 2.2 `airline_runtime.py` — core runtime

- **职责**: `/chat` 主编排器。`AirlineCustomerServiceRuntime.handle_message()` 是整个请求的处理入口，串联所有步骤。
- **/chat 主链路**: 作为入口被 `chat.py` 调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/api/chat.py` (lazy import)
- **主要函数/类**:
  - `AirlineCustomerServiceRuntime` — 主类
    - `handle_message()` — 请求入口
    - `_dispatch()` — 路由分发
    - `_dispatch_general_chat()` — 小聊
    - `_dispatch_pending_action()` — 执行 pending
    - `_dispatch_knowledge_policy()` — 政策咨询
    - `_dispatch_simple_rule()` — 简单查询
    - `_dispatch_policy_tool_answer()` — 政策+工具混合
    - `_dispatch_action_prepare()` — 创建 pending
    - `_dispatch_scenario_agent()` — LLM 场景代理
    - `_dispatch_order_context_switch()` — 订单上下文切换
    - `_generate_answer()` — LLM 生成回复
    - `_execute_read_only_tools()` / `_execute_sensitive_tools()` — 工具调度
  - `_write_trace_record()` — Trace 写入（独立 DB session）
  - 辅助函数: `_tool_summary()`, `_analyze_seat_preferences()`, `_build_merged_context()`, `_fast_chat_reply()`

---

### 2.3 `executor.py` — core runtime

- **职责**: 工具调度的安全门禁。执行工具前先检查 intent_level（状态修改工具仅允许 `execute`），并调用 `policy_checker` 校验业务规则。
- **/chat 主链路**: 是 — 被 `airline_runtime.py` 和 `seat_change_workflow.py` 调用
- **是否只用于 eval**: 否（也被 eval 的 `loop.py` 用）
- **被 import 者**:
  - `app/agent/airline_runtime.py`
  - `app/agent/seat_change_workflow.py`
  - `app/agent/loop.py` (legacy eval path)
  - `app/api/tools.py`
- **主要函数/类**:
  - `ExecutionResult` — 执行结果 dataclass
  - `execute_tool()` — 核心函数：查 TOOL_REGISTRY → 硬 gate → policy check → 执行
  - `STATE_CHANGING_TOOLS` — `{"cancel_order", "change_seat", "execute_upgrade"}`

---

### 2.4 `input_normalizer.py` — core runtime

- **职责**: 将原始用户消息归约为结构化意图字典。基于关键词字典进行域检测、动作类型分类、座位号提取、费用/政策/执行请求检测。
- **/chat 主链路**: 是 — 被 `airline_runtime.py` 第一步调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/airline_runtime.py`
- **主要函数**:
  - `normalize_user_input()` — 主 API
  - `_detect_pure_confirmation()` — 纯确认检测（V2.0.3.3.1）
  - `_detect_followup()` — 后续追问检测
  - `_detect_implicit_reference()` — 隐式引用检测
  - `_detect_domain_enhanced()` — 增强域检测
  - `_detect_action_type()` — 动作类型分类

---

### 2.5 `intent_router.py` — core runtime

- **职责**: 路由决策树。根据 `normalized` 输入决定走哪个处理分支（pending_action / unsupported / knowledge_policy / simple_rule / policy_tool_answer / clarification / scenario_agent）。
- **/chat 主链路**: 是 — 被 `airline_runtime.py` 在 `_dispatch` 之前调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/airline_runtime.py`
- **主要函数/常量**:
  - `route_intent()` — 主 API
  - `STATE_CHANGING_TOOLS`, `READ_ONLY_ROUTES` — 导出的常量
  - 路由工厂: `_route_pending_action()`, `_route_action_prepare()`, `_route_unsupported()`, `_route_knowledge_policy()`, `_route_simple_rule()`, `_route_policy_tool_answer()`, `_route_scenario_agent()`, `_route_clarification()`

---

### 2.6 `task_gateway.py` — core runtime

- **职责**: 确定性 gate，在 `intent_router` 之前抢先决策本轮类型。处理直接座位选择（如 "14A"）、订单上下文切换、纯确认/拒绝等强结构化信号。
- **/chat 主链路**: 是 — 被 `airline_runtime.py` 在 `route_intent` 之前调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/airline_runtime.py`
- **主要函数/类**:
  - `decide_turn()` — 核心 gate 函数，返回 `RuntimeDecision`
  - 依赖 `runtime_turn.py` 的 `TurnIntent`, `RuntimeDecision`, `RouteType`

---

### 2.7 `pending_manager.py` — core runtime

- **职责**: 集中管理 `pending_action` 的完整生命周期：创建、读取、过期判断、清理、恢复。
- **/chat 主链路**: 是 — 被 `airline_runtime.py` 多处调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/airline_runtime.py`
- **主要函数**:
  - `get_pending()` — 读取
  - `is_pending_expired()` — 过期判断
  - `clear_pending()` — 清理
  - `create_pending()` — 创建统一 pending
  - `can_execute_pending()` — 确认/拒绝判断
  - `handle_expired_pending_for_turn()` — 每轮过期清理
  - `try_recover_expired_pending()` — 过期恢复

---

### 2.8 `order_resolver.py` — core runtime

- **职责**: 按明确优先级链解析订单引用：normalized_order_id → explicit_order_id → 指示代词 + session → 隐式引用 + session → Mem0 → session context fallback → 用户唯一活跃订单 → 多候选 → 无候选。
- **/chat 主链路**: 是 — 被 `airline_runtime.py` 每个 dispatch 分支调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/airline_runtime.py`
- **主要函数**:
  - `resolve_order_reference()` — 主 API
  - `_extract_normalized_order_id()` — 变形归一化
  - `_resolved()` / `_unresolved()` — 结果工厂

---

### 2.9 `plan_executor.py` — core runtime

- **职责**: 确定性执行 LLM `plan_scenario()` 产出的 subgoals。将 LLM 的抽象子目标名（如 `recommend_seat`）映射到具体工具（如 `get_seat_map`），按序执行只读工具。写工具始终跳过。
- **/chat 主链路**: 是 — 被 `airline_runtime.py` 的 `_dispatch_scenario_agent` 调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/airline_runtime.py`
- **主要函数**:
  - `normalize_subgoal_name()` — 子目标名归并
  - `execute_plan_subgoals()` — 按序执行只读工具
  - `merge_plan_results_into_tool_results()` — 合并结果

---

### 2.10 `policy_checker.py` — core runtime

- **职责**: 取消订单/换座前的业务规则校验。检查订单状态、航班状态、退款条件、座位可用性、exit row 资格、premium 限制等。
- **/chat 主链路**: 是 — 被 `executor.py` 在执行 `cancel_order` / `change_seat` 前调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/executor.py`
- **主要函数/类**:
  - `PolicyResult` — 校验结果 dataclass
  - `check_cancel_order()` — 取消订单 5 条业务规则
  - `check_change_seat()` — 换座 6 条业务规则

---

### 2.11 `scenario_planner.py` — core runtime

- **职责**: 用 LLM 将用户消息规划为结构化场景计划（scenario / workflow / intent_level / subgoals / sensitive_action 等）。LLM 失败时 regex 回退。作为 `/chat` 主链路的 `_dispatch_scenario_agent` 使用的规划能力。
- **/chat 主链路**: 是 — 被 `airline_runtime.py` 的 `_dispatch_scenario_agent` 调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/airline_runtime.py`
- **主要函数**:
  - `plan_scenario()` — 主 API（LLM 优先，regex 回退）
  - `_regex_plan()` — 规则回退
  - `_build_confirmation_plan()` — 确认/拒绝的续接计划
  - `_normalize_plan()` — 字段默认值填充

---

### 2.12 `seat_change_workflow.py` — core runtime

- **职责**: 确定性换座状态机。三阶段: `prepare` (验证可用性, 创建 pending) → `executing` (执行换座) → `verified_success` / `verification_failed`。
- **/chat 主链路**: 是 — 被 `airline_runtime.py` 的 `_dispatch_pending_action` 和 `_dispatch_action_prepare` 调用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/airline_runtime.py`
- **主要函数**:
  - `prepare_seat_change()` — 准备阶段
  - `execute_pending_seat_change()` — 执行 + 验证
  - `verify_order_seat()` — DB 验证当前座位
  - `is_pending_action_expired()` — 过期检查

---

### 2.13 `runtime_turn.py` — core runtime

- **职责**: 纯数据结构文件。定义 `RouteType` 常量、`TurnIntent`、`RuntimeDecision`、`PendingAction`、`SeatRecommendation` 等 dataclass。
- **/chat 主链路**: 是 — 被 `task_gateway.py` 和 `airline_runtime.py` 使用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/task_gateway.py`
  - `app/agent/airline_runtime.py`（仅 import `RouteType`）
- **主要类**:
  - `RouteType` — 路由类型常量类
  - `TurnIntent` — 从 normalized dict 提取的稳定视图
  - `RuntimeDecision` — task_gateway 产出的一次性决策
  - `PendingAction` — 统一 pending 结构
  - `SeatRecommendation` — 座位推荐
  - `intent_from_normalized()` — 工厂函数

---

### 2.14 `trace.py` — core runtime

- **职责**: Trace 记录管理。将 `/chat` 每轮的工具调用、决策、pending 生命周期写入 `traces` + `trace_steps` 表。
- **/chat 主链路**: 是（在 `_write_trace_record` 中 lazy import）— 也被 eval 的 `loop.py` / `runner.py` 使用
- **是否只用于 eval**: 否
- **被 import 者**:
  - `app/agent/airline_runtime.py` (lazy import)
  - `app/agent/loop.py` (legacy eval path)
  - `app/eval/runner.py` (legacy eval path)
- **主要类**:
  - `TraceManager` — `__init__`, `save_trace()`, `add_step()`, `finish()`, `fail()`

---

### 2.15 `loop.py` — legacy eval path

- **职责**: 旧 LLM 多轮工具调用循环（agent loop）。驱动 LLM 反复调用工具直到给出 `final_answer`。**不在 `/chat` 主链路中使用**，仅被 `eval/runner.py` 用于评测。
- **/chat 主链路**: 否
- **是否只用于 eval**: 是
- **被 import 者**:
  - `app/eval/runner.py`
- **主要函数/类**:
  - `AgentRunResult` — dataclass
  - `build_system_prompt()` — 构建 system prompt
  - `run_agent_loop()` — 主循环
  - `parse_llm_response()` — JSON 解析

---

### 2.16 `response_postprocessor.py` — legacy eval path

- **职责**: 给 `need_confirmation` 级别但缺少确认提示的回复自动追加"如需继续XX，请您确认后我再为您处理。"
- **/chat 主链路**: 否
- **是否只用于 eval**: 是
- **被 import 者**:
  - `app/eval/runner.py`
- **主要函数**:
  - `ensure_confirmation_prompt()` — 主函数

---

### 2.17 `verifier.py` — legacy eval path

- **职责**: 评测任务执行结果的自动校验。检查 trace 完整性、expected_final_state（DB 状态）、must_call_tools、forbidden_tools、policy_should_pass、expected_answer_keywords、DB 一致性、intent_level 专项规则。
- **/chat 主链路**: 否
- **是否只用于 eval**: 是
- **被 import 者**:
  - `app/eval/runner.py`
- **主要函数/类**:
  - `VerificationResult` — 校验结果 dataclass
  - `verify_task_result()` — 主校验函数

---

### 2.18 `workflow_router.py` — legacy eval path

- **职责**: 按 task_type 精确匹配 workflow，未知时 fallback 到 keyword 匹配。确定 `WorkflowRoute`（workflow_name + allowed_tool_names）。
- **/chat 主链路**: 否
- **是否只用于 eval**: 是
- **被 import 者**:
  - `app/eval/runner.py`
  - `app/agent/workflow_planner.py`
- **主要函数/类**:
  - `WorkflowRoute` — dataclass
  - `select_workflow()` — 主 API
  - `_route_by_task_type()` / `_route_by_keywords()` — 内部路由

---

### 2.19 `workflow_planner.py` — legacy eval path

- **职责**: 根据 `WorkflowRoute` 构建应预执行的只读工具列表。敏感工具永远不在此列表中。
- **/chat 主链路**: 否
- **是否只用于 eval**: 是
- **被 import 者**:
  - `app/eval/runner.py`
- **主要函数**:
  - `build_tool_plan()` — 主函数

---

### 2.20 `workflow_executor.py` — legacy eval path

- **职责**: 确定性预执行计划中的只读工具，生成结果摘要文本注入 AgentLoop 的 user message。
- **/chat 主链路**: 否
- **是否只用于 eval**: 是
- **被 import 者**:
  - `app/eval/runner.py`
- **主要函数/类**:
  - `PreExecResult` — dataclass
  - `pre_execute_readonly_tools()` — 主函数

---

### 2.21 `simple_executor.py` — legacy eval path

- **职责**: 对高置信 read-only 任务（order_query / flight_query / refund_inquiry）直接跳过 LLM 调用，用模板生成回答。`/chat` 中 `airline_runtime.py` 的 `_fast_chat_reply` 已覆盖类似场景。
- **/chat 主链路**: 否
- **是否只用于 eval**: 是
- **被 import 者**:
  - `app/eval/runner.py`
- **主要函数/类**:
  - `SimpleExecuteResult` — dataclass
  - `try_simple_direct_execute()` — 主函数

---

### 2.22 `tool_router.py` — legacy eval path

- **职责**: 按 task_type × intent_level 精确映射允许的工具名列表。**`airline_runtime.py` 不需要这个**，因为它自己用 `_execute_read_only_tools` / `_execute_sensitive_tools` 硬编码工具调用逻辑。
- **/chat 主链路**: 否
- **是否只用于 eval**: 是（但当前甚至不直接被任何文件 import）
- **被 import 者**: **无** — 未在任何文件中被引用
- **主要函数**:
  - `select_tools_for_task()` — 主函数

---

## 3. /chat 主链路流程图

```
POST /chat                              (app/api/chat.py)
  │
  ▼
AirlineCustomerServiceRuntime
  .handle_message()                     (airline_runtime.py)
  │
  ├─[0a] _build_scratchpad_context()     — 从 session 构建短期上下文
  ├─[0b] Mem0Adapter.build_memory_context() — 长期记忆上下文
  ├─[0c] _build_merged_context()         — 合并 scratchpad + Mem0
  │
  ├─[1] normalize_user_input()           (input_normalizer.py)
  │     → 返回 normalized dict
  │
  ├─[2] decide_turn()                    (task_gateway.py)
  │     → 返回 RuntimeDecision (route)
  │     └─ 依赖: runtime_turn.py (RouteType, TurnIntent, RuntimeDecision)
  │
  ├─[2a] handle_expired_pending_for_turn() (pending_manager.py)
  │
  ├─[3] 按 decision.route 分支:
  │   ├─ GENERAL_CHAT → _dispatch_general_chat()
  │   ├─ PENDING_CONFIRMATION → route_intent() → _dispatch()
  │   │     └─ intent_router.py
  │   ├─ ORDER_CONTEXT_REQUEST → _dispatch_order_context_switch()
  │   ├─ SEAT_SELECTION → _resolve_seat_selection() / try_recover_expired_pending()
  │   └─ BUSINESS_QUERY (default) →
  │       ├─ _fast_chat_reply() — 模板快速通道
  │       └─ route_intent() → _dispatch()   (intent_router.py)
  │           │
  │           ├─ route=unsupported → _dispatch_result()
  │           ├─ route=clarification → _dispatch_result()
  │           ├─ route=pending_action → _dispatch_pending_action()
  │           │   └─ execute_pending_seat_change() (seat_change_workflow.py)
  │           │       └─ execute_tool() → policy_checker.py
  │           ├─ route=knowledge_policy → _dispatch_knowledge_policy()
  │           │   └─ resolve_order_reference() (order_resolver.py)
  │           ├─ route=simple_rule → _dispatch_simple_rule()
  │           │   └─ resolve_order_reference() (order_resolver.py)
  │           ├─ route=policy_tool_answer → _dispatch_policy_tool_answer()
  │           │   └─ resolve_order_reference() (order_resolver.py)
  │           ├─ route=action_prepare → _dispatch_action_prepare()
  │           │   ├─ resolve_order_reference() (order_resolver.py)
  │           │   └─ prepare_seat_change() (seat_change_workflow.py)
  │           ├─ route=order_context_switch → _dispatch_order_context_switch()
  │           └─ route=scenario_agent (default) → _dispatch_scenario_agent()
  │               ├─ plan_scenario() (scenario_planner.py)
  │               ├─ resolve_order_reference() (order_resolver.py)
  │               ├─ execute_plan_subgoals() (plan_executor.py)
  │               ├─ _execute_read_only_tools() — get_order_info/get_flight_info/...
  │               └─ _execute_sensitive_tools()
  │                   └─ execute_tool() (executor.py)
  │                       └─ check_cancel_order() / check_change_seat() (policy_checker.py)
  │
  ├─[4] _update_scratchpad() — 同步 session 状态
  ├─[5] Mem0Adapter.add_turn() — 写入长期记忆
  ├─[6] _session_summary() — 构建响应
  ├─[V2.4] _write_trace_record() → TraceManager (trace.py)
  │
  ▼
  return ChatResponse
```

---

## 4. New eval path (main runtime) — V2.4+

```
run_eval_runtime() / run_single_task_runtime()   (eval/runtime_runner.py)
  │
  ├─ AirlineCustomerServiceRuntime
  │   .handle_message()                    (airline_runtime.py)
  │   └─ 完整 /chat 主链路
  │       input_normalizer → task_gateway → intent_router
  │       → pending_manager → order_resolver → executor
  │       → scenario_planner → plan_executor → trace
  │
  └─ 验证 (无 LLM 参与):
      ├─ check_case_traces()              (eval/trace_checker.py)
      ├─ verify_final_state()             (eval/state_verifier.py)
      └─ check_expected_keywords()        (eval/answer_check.py)
```

**使用方:**
- `scripts/run_smoke_eval.py` — smoke eval (V2.4, 手动构造)
- `app/eval/runtime_runner.py` — 通用 business eval (新增)
- 未来: `scripts/run_eval.py` 可以切换到这个 runner

---

## 4b. Legacy eval path (保留用于历史对比)

```
run_eval() / run_single_task()           (eval/runner.py)          ← LEGACY
  │
  ├─ select_workflow()                    (workflow_router.py)     ← LEGACY
  ├─ build_tool_plan()                    (workflow_planner.py)    ← LEGACY
  ├─ pre_execute_readonly_tools()         (workflow_executor.py)   ← LEGACY
  ├─ try_simple_direct_execute()          (simple_executor.py)     ← LEGACY
  ├─ run_agent_loop()                     (loop.py)               ← LEGACY
  │   └─ execute_tool()                   (executor.py)           ← SHARED
  │       └─ policy_checker.py                                    ← SHARED
  ├─ TraceManager                         (trace.py)              ← SHARED
  ├─ ensure_confirmation_prompt()         (response_postprocessor.py) ← LEGACY
  └─ verify_task_result()                 (verifier.py)           ← LEGACY
```

**使用方:**
- `scripts/run_eval.py` — 旧 business eval (保留用于历史对比)
- 确认主链路 parity 后可废弃整组 legacy 文件

---

## 5. 类别汇总

### 5.1 core runtime (13 个文件 — `/chat` 主链路必须保留)

| 文件 | 简述 |
|------|------|
| `airline_runtime.py` | 主编排器 |
| `executor.py` | 工具执行 + Policy 门禁 |
| `input_normalizer.py` | 输入归一化 |
| `intent_router.py` | 路由决策树 |
| `task_gateway.py` | 确定性 turn gate |
| `pending_manager.py` | pending 生命周期 |
| `order_resolver.py` | 订单引用解析 |
| `plan_executor.py` | plan subgoal 执行 |
| `policy_checker.py` | 业务规则校验 |
| `scenario_planner.py` | LLM 场景规划 |
| `seat_change_workflow.py` | 换座状态机 |
| `runtime_turn.py` | 数据结构 |
| `trace.py` | Trace 记录 |

### 5.2 routing / parsing (5 个文件)

| 文件 | 简述 |
|------|------|
| `input_normalizer.py` | 输入解析 |
| `intent_router.py` | 意图路由 |
| `task_gateway.py` | Turn gate 决策 |
| `order_resolver.py` | 订单解析 |
| `scenario_planner.py` | 场景规划（LLM routing 的上游） |

### 5.3 pending / safety (3 个文件)

| 文件 | 简述 |
|------|------|
| `pending_manager.py` | pending 管理 |
| `policy_checker.py` | 业务规则校验 |
| `seat_change_workflow.py` | 换座安全状态机 |

### 5.4 tool execution (2 个文件)

| 文件 | 简述 |
|------|------|
| `executor.py` | 工具执行门禁 |
| `plan_executor.py` | 确定性子目标执行 |

### 5.5 trace (1 个文件)

| 文件 | 简述 |
|------|------|
| `trace.py` | Trace 记录 |

### 5.6 legacy eval path (8 个文件 — 仅被旧 `eval/runner.py` 使用)

| 文件 | 简述 |
|------|------|
| `loop.py` | 旧 LLM 工具调用循环 |
| `response_postprocessor.py` | 确认提示后处理 |
| `verifier.py` | 旧评测校验 (被 `eval/runner.py` import) |
| `workflow_router.py` | 旧 workflow 路由 (被 `eval/runner.py` + `workflow_planner.py` import) |
| `workflow_planner.py` | 旧工具计划构建 |
| `workflow_executor.py` | 旧预执行器 |
| `simple_executor.py` | 旧快速路径 |
| `tool_router.py` | **未被任何文件 import，完全孤立** |

### 5.7 new eval path (main runtime — V2.4+)

| 文件 | 简述 |
|------|------|
| **`app/eval/runtime_runner.py`** | **新增**: 调用 `AirlineCustomerServiceRuntime.handle_message()` 的 eval runner |
| `app/eval/trace_checker.py` | 基于 trace 的工具安全检查 (被 smoke eval + runtime_runner 使用) |
| `app/eval/state_verifier.py` | 数据库最终状态断言 (被 smoke eval + runtime_runner 使用) |
| `scripts/run_smoke_eval.py` | V2.4 smoke eval (手动构造 cases，使用 main runtime) |

### 5.8 optional / unused (1 个文件)

| 文件 | 简述 |
|------|------|
| `tool_router.py` | 未被任何文件 import，完全孤立 |

---

## 6. 总结

### 6.1 当前主链路必须保留的文件 (13 个)

```
airline_runtime.py
executor.py
input_normalizer.py
intent_router.py
task_gateway.py
pending_manager.py
order_resolver.py
plan_executor.py
policy_checker.py
scenario_planner.py
seat_change_workflow.py
runtime_turn.py
trace.py
```

### 6.2 Eval 现状：legacy vs new (main runtime)

| Eval 入口 | 使用的 eval runner | 使用的 agent loop | 状态 |
|-----------|-------------------|-------------------|------|
| `scripts/run_eval.py` | `app/eval/runner.py` | `loop.py` (LLM 工具调用循环) | **legacy** — 保留用于历史对比 |
| `scripts/run_smoke_eval.py` | 内联 (手动 case 循环) | `airline_runtime.py` (主 runtime) | **new** — V2.4, 已使用主链路 |
| **`app/eval/runtime_runner.py`** | **新增** | `airline_runtime.py` (主 runtime) | **new** — 通用 business eval |

**Legacy eval 使用的 agent 文件 (8 个 — 只在旧 `eval/runner.py` 中使用):**

```
loop.py                   — 旧 LLM 工具调用循环
response_postprocessor.py — 确认提示自动追加
verifier.py               — 评测校验 (旧格式)
workflow_router.py        — task_type/keyword 选 workflow
workflow_planner.py       — 构建工具执行计划
workflow_executor.py      — 预执行只读工具
simple_executor.py        — 快速路径执行器
tool_router.py            — 未被任何文件 import (完全孤立)
```

**New eval 使用的 agent 文件 (主 runtime + new verifier):**

```
airline_runtime.py        — 主编排器 (/chat 同款)
executor.py               — 工具执行 (SHARED)
trace.py                  — Trace 记录 (SHARED)
eval/trace_checker.py     — 工具安全检查 (new verifier)
eval/state_verifier.py    — DB 状态断言 (new verifier)
eval/answer_check.py      — 关键词检查 (SHARED)
eval/runtime_runner.py    — 新增 runner
```

### 6.3 可疑 legacy 文件 (8 个 — 只服务于 eval/runner.py)

这些文件构成了一条**与主链路并行的旧架构**：`workflow_router → workflow_planner → workflow_executor → loop → trace → response_postprocessor → verifier`。它们在 `/chat` 中完全不参与。

### 6.4 未来可以合并或废弃的文件

| 优先级 | 文件 | 建议 |
|--------|------|------|
| **高** | `tool_router.py` | **无人 import**，可直接删除 |
| **高** | `simple_executor.py` | `/chat` 已有 `_fast_chat_reply()` 覆盖相同场景，如果 eval 不再需要可废弃 |
| **中** | `workflow_router.py` + `workflow_planner.py` + `workflow_executor.py` | 三件套构成旧 eval workflow 架构，与主链路的 `task_gateway → intent_router → plan_executor` 功能重叠。如果确认 `runtime_runner.py` parity，三个可一起废弃 |
| **中** | `loop.py` | 旧 agent loop，已由 `airline_runtime.py` 取代 |
| **中** | `response_postprocessor.py` | 简单的字符串追加逻辑（~40 行），其功能 `airline_runtime.py` 的 `_generate_answer()` 中的 consistency rewrite guard 已部分覆盖 |
| **中** | `verifier.py` | 旧评测校验，已被 `trace_checker.py` + `state_verifier.py` 取代 |
| **低** | `runtime_turn.py` 中的 `PendingAction` / `SeatRecommendation` | 当前只在 `task_gateway.py` 中作为类型定义存在，未被充分使用
