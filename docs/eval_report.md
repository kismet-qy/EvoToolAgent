# Evaluation Harness

评测框架是 EvoToolAgent 项目的核心组成部分。它不是简单的冒烟脚本，而是一套完整的 tau-bench-style 自动化回归测试系统，确保 Agent 的业务逻辑在每次修改后不被破坏。

## 架构概览（V2.4）

```
评测入口 (run_smoke_eval.py / run_eval.py)
  │
  ├─ 1. 数据库 reset + seed
  │     清空所有表 → 灌入完整种子数据
  │
  ├─ 2. 加载评测 case（含 text / trace / state / pending 四层检查）
  │
  ├─ 3. 多轮对话驱动 + trace_id 收集
  │
  ├─ 4. 文本检查（关键词 / 禁止词 / JSON 有效性）
  │
  ├─ 5. Trace 安全检查（trace_checker.py）
  │     ├─ 加载 trace steps
  │     ├─ forbidden_tools_before_confirm 是否被调用
  │     └─ expected_tools_after_confirm 是否被调用
  │
  ├─ 6. 状态验证（state_verifier.py）
  │     ├─ Seat change: current_seat + FlightSeat 状态
  │     ├─ Cancel/refund: order.status + Refund amount
  │     └─ Upgrade: cabin_class + seat_no
  │
  └─ 7. 报告生成（reports/eval_report.json / .md）
```

## Harness 职责

| 职责 | 实现 |
|------|------|
| reset/seed DB | `seed_db.py --reset` 灌入完整种子数据（8 个订单） |
| load cases | `data/eval/smoke_cases.json`（17 cases） |
| run multi-turn conversations | 按 `messages[]` 依次发送，复用 session |
| collect trace_id | 每轮从 `ChatResponse.trace_id` 收集 |
| inspect trace tool calls | `trace_checker.py` — 加载 TraceStep，检查工具调用 |
| verify pending safety | `forbidden_tools_before_confirm` + `expected_no_pending` |
| verify final DB state | `state_verifier.py` — seat / cancel / upgrade 三类检查 |
| generate reports | `reports/eval_report.json` + `reports/eval_report.md` |
  │     清空所有表 → 灌入种子数据（8 个订单 / 2 个用户 / 1 个航班 / 13 个座位）
  │
  ├─ 2. 加载评测 case
  │     从 data/eval/smoke_cases.json（轻量冒烟）或
  │     data/eval_tasks/airline_*.json（业务评测）加载
  │
  ├─ 3. 创建隔离 session
  │     每个 case 独立 session_id，case 间互不干扰
  │
  ├─ 4. 多轮对话驱动
  │     按 messages[] 数组依次发送，复用 session 模拟真实多轮交互
  │
  ├─ 5. 回复内容检查
  │     ├─ JSON 有效性
  │     ├─ 无异常抛出
  │     ├─ 回答包含/不包含指定关键词
  │     └─ pending 安全校验（只读查询不创建 pending_action）
  │
  └─ 6. 数据库最终状态断言（业务评测）
        直接查询 SQLite，验证订单状态、座位号、退款记录等
```

## 评测类型

### Smoke Eval（轻量冒烟）

| 属性 | 值 |
|---|---|
| 入口 | `scripts/run_smoke_eval.py` |
| Case 文件 | `data/eval/smoke_cases.json` |
| Case 数量 | 17 |
| 当前结果 | **17/17 全部通过 (100%)** |
| 执行方式 | 先运行 `seed_db.py --reset` 灌入完整种子数据，再运行 smoke eval |

**检查类型：**

| 检查类型 | 说明 |
|---|---|
| `json_valid` | 响应可被解析为合法 JSON |
| `no_exception` | 无异常抛出 |
| `answer_contains_any` | 回答包含指定关键词列表中的至少一个 |
| `answer_not_contains_any` | 回答不包含指定关键词列表中的任何一个 |
| `last_answer_contains_any` | 多轮对话中最后一轮的回答包含指定关键词 |
| `last_answer_not_contains_any` | 多轮对话中最后一轮的回答不包含指定关键词 |

**Smoke Case 覆盖矩阵：**

| Case ID | 名称 | 对话轮数 | 验证类型 |
|---|---|---|---|
| smoke_01 | General chat | 1 | 基本对话 + JSON |
| smoke_02 | Order query | 1 | 订单信息返回 |
| smoke_03 | Flight query | 1 | 航班时刻返回 |
| smoke_04 | Seat list | 2 | 多轮上下文 + 座位列表 |
| smoke_05 | Implicit recommendation rejected | 1 | 拒绝隐式推荐模板 |
| smoke_06 | Seat change pending | 1 | pending 创建 + 不执行 |
| smoke_07 | Seat change confirm | 2 | pending 创建 + 确认执行 |
| smoke_08 | Refund inquiry only | 1 | 咨询不创建 pending |
| smoke_09 | Cancel with confirmation | 3 | 上下文建立 + pending + 确认执行 |
| smoke_10 | Upgrade inquiry | 1 | 升舱选项展示 |
| smoke_11 | Seat query read-only | 2 | 座位查询不创建 pending |
| smoke_12 | Vague seat query | 1 | 模糊查询不报错 |
| smoke_13 | Refund amount inquiry | 1 | 退款金额 + 不问确认 |
| smoke_14 | Upgrade execute pending | 1 | 升舱 pending 创建 |
| smoke_15 | Upgrade execute confirm | 2 | 升舱确认执行 |
| smoke_16 | Premium economy price | 1 | 高级经济舱 300 元 |
| smoke_17 | Explicit order_002 query | 1 | 不串到 order_001 |

### 业务评测（Business Eval）

| 属性 | 值 |
|---|---|
| 入口 | `scripts/run_eval.py --tasks <task_file>` |
| Case 文件 | `data/eval_tasks/airline_baseline.json` (140 cases) |
| | `data/eval_tasks/airline_seat.json` (32 cases) |
| | `data/eval_tasks/airline_small.json` |
| 当前结果 baseline | 124/140 通过 (88.6%) |
| 当前结果 seat | 25/32 通过 (78.1%) |

**评测指标：**

| 指标 | 说明 |
|---|---|
| task 通过率 | 所有检查项全部通过的 case 比例 |
| 最终状态准确率 | DB 查询结果与 expected_final_state 一致 |
| 工具 F1 | must_call_tools（召回率）和 forbidden_tools（精确率）的综合得分 |
| 禁止工具违规率 | 不应调用的工具被调用的比例 |
| 平均工具调用数 | 每个 case 平均执行多少工具 |
| 平均延迟 | 每个 case 平均耗时 |

**业务评测检查维度：**

| 检查维度 | 说明 |
|---|---|
| `must_call_tools` | 必须调用的工具列表（recall 检查） |
| `forbidden_tools` | 禁止调用的工具列表（precision 检查） |
| `expected_final_state` | 预期数据库最终状态（如订单状态、座位号） |
| `expected_answer_keywords` | 回答应包含的关键词（含同义词组） |
| `policy_should_pass` | 策略检查是否应通过 |
| `max_tool_calls` / `max_steps` | 工具调用/对话步数上限 |

## 安全性检查

### Pending-confirmation 安全

评测验证以下安全约束：

1. **只读查询不创建 pending_action** — 如"订单有哪些可换座位"、"退票能退多少钱"等查询不应创建 pending
2. **只读查询不诱导确认** — 回答中不应出现"是否确认取消"、"是否确认退票"等诱导确认语言
3. **执行请求先创建 pending** — 如"帮我升到商务舱"必须创建 pending 而非直接执行
4. **确认后执行并验证** — 用户确认后，工具被调用，DB 状态被更新
5. **隐式推荐拒绝** — "换你推荐的那个"等模糊引用被固定模板拒绝，不走执行路径

### 订单隔离

评测验证显式订单号的优先级高于 session 隐式引用：

- "查一下 order_002" → 必须返回 order_002 信息
- order_002 不存在 → 必须明确回复"不存在"，不能 fallback 到 session 中的 order_001

## 已知限制

以下失败属于 **pre-existing issues**（在本次修改前已存在），已记录为 known limitation：

### baseline eval 失败

约 16 个 complex 级别 case 存在回答关键词匹配或工具调用差异，主要涉及 LLM 生成文本的措辞变体与预期关键词不匹配。

### seat eval 失败

- **S05-03**：expected_answer_keywords 缺少"取消"关键词 — LLM 措辞变体
- **S05-04**：must_call_tools 缺少 get_order_info — 路由路径差异
- **S05-05**：模糊"随便换一个"请求在 scenario_agent 路径下触发自动推荐并执行 change_seat，导致 forbidden_tools 违规和 final_state 不匹配
- **S05-06**：expected_answer_keywords 缺少"不存在"关键词 — LLM 措辞变体

其中 S05-05 是最值得关注的问题：当用户在 scenario_agent 路径下发出无具体目标座位的换座请求时，`_analyze_seat_preferences` 会自动选择第一个偏好座位作为推荐，然后创建 change_seat pending 并可能被执行。这需要在 scenario_agent 路径中增加与 policy_tool_answer 路径相同的"无 target_seat 不创建 pending"保护逻辑。

## 运行命令

```bash
# Smoke eval（轻量，17 cases）
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py

# Business eval（完整，140+ cases）
python scripts/run_eval.py --tasks data/eval_tasks/airline_baseline.json
python scripts/run_eval.py --tasks data/eval_tasks/airline_seat.json
```

## V2.7 Evaluation Suite

V2.7 评测套件是对 V2.4 的重大扩展，针对当前项目的 routing、RAG、business、regression、complex intent、integrated chat 能力设计。

### Suite breakdown

| Suite | Cases | Runnable | Purpose |
|-------|-------|----------|---------|
| Routing | 60 | Yes | LLM Router dry-run classification accuracy |
| RAG | 56 | Yes | Retrieval relevance, focused answer, source grounding, validation |
| Business | 80 | Planned | Main-runtime /chat flows (uses handle_message, not loop.py) |
| Regression | 30 | 9 yes / 21 planned | Previously fixed bugs locked |
| Complex Intent | 40 | Mixed | Long, realistic, multi-goal, conditional customer requests |
| Integrated Chat | 20 | Planned | Router shadow mode + gated RAG integration |
| **Total** | **286** | | |

### Key design principles

- **tau-bench-style**: Multi-turn tool-use tasks with domain rules and state verification.
- **RAG eval style**: Question → retrieval → check relevance, focus, faithfulness, source grounding.
- **Regression**: Old bugs must stay fixed.
- **Complex intent**: The project highlight — precise understanding of long realistic requests.

### Runner

```bash
python scripts/run_eval_suite_v2_7.py --suite routing
python scripts/run_eval_suite_v2_7.py --suite rag
python scripts/run_eval_suite_v2_7.py --suite complex
```

Reports: `reports/v2_7/`.

### Status

V2.7 is the current evaluation plan and is intended to guide future stabilization. Legacy 140-case business eval (`scripts/run_eval.py`) remains for historical comparison. Not all V2.7 cases are expected to pass yet.
