# SOP Candidate Generation (V1.3)

## 概述

V1.3 从已通过 Verifier 的成功任务轨迹中自动生成 SOP candidate。这一步**只负责沉淀成功经验**，不负责运行时使用 SOP。

## 为什么只从 passed == True 的轨迹生成 SOP

失败的轨迹可能包含错误行为（调用不该调的工具、遗漏必要步骤、回答缺失关键信息），不应被沉淀为标准操作流程。只有经过 Verifier 全面验证的成功轨迹才是可靠的经验来源。

## 为什么第一版不用 LLM 生成 SOP

1. **可解释性** — 规则生成的 SOP 字段是确定性的，可直接审查和审计。
2. **低成本** — 不需要额外的 LLM API 调用。
3. **可迭代** — 规则可以先建立基线，后续版本可以用 LLM 增强（如自然语言 precondition 描述）。

## SOPCandidate 字段含义

| 字段 | 含义 |
|------|------|
| `sop_id` | 唯一标识，格式 `sop_{domain}_{task_type}_{intent_level}_{hash}` |
| `domain` | 业务域，固定 `airline` |
| `task_type` | 从 tool_sequence 推断的任务类型 |
| `intent_level` | 用户意图级别 (execute / need_confirmation / query_only) |
| `category` | 任务类别 (normal / policy_conflict / query / abnormal / boundary) |
| `tool_sequence` | Agent 实际调用的工具序列，SOP 的核心 |
| `required_tools` | 原任务定义的必须调用工具 |
| `forbidden_tools` | 原任务定义的禁止调用工具 |
| `response_obligations` | 回复义务（如确认提示、异常解释） |
| `preconditions` | 前置条件（如 intent_level == execute） |
| `postconditions` | 后置条件（如数据库状态不变更） |
| `source_task_ids` | 聚合源任务 ID 列表 |
| `source_trace_ids` | 聚合源 trace ID 列表 |
| `success_count` | 该 SOP 模式成功次数 |
| `avg_llm_calls` | 平均 LLM 调用次数 |
| `avg_total_tokens` | 平均 token 消耗 |
| `avg_latency_ms` | 平均总延迟 |
| `status` | 默认 `candidate`，后续版本可升级为 `active` / `deprecated` |

## tool_sequence 为什么是 SOP 的核心

SOP 的本质是"在这种场景下，Agent 应该按什么顺序调用哪些工具"。例如：

- `cancel_order` task_type 的成功轨迹总是 `get_order_info → calculate_refund → cancel_order`，这是可复用的模式。
- `order_lookup` task_type 只需 `get_order_info`，不需要其他工具。

SOP Memory (V1.4) 将基于 tool_sequence 做检索匹配。

## task_type 推断规则

| tool_sequence 特征 | task_type |
|-------------------|-----------|
| 包含 cancel_order | `cancel_order` |
| 包含 calculate_refund，不含 cancel_order | `refund_inquiry` |
| 仅 get_order_info | `order_lookup` |
| 包含 get_flight_info，不含 cancel_order | `flight_lookup` |
| 其他 | `general_tool_task` |

## 后续版本规划

- **V1.4 SOP Memory** — 存储与检索 SOP candidates。
- **V1.5 实验** — 评估不同 SOP prompt 策略。
- **V1.6 SOP-guided Executor** — 在 Agent loop 中使用 SOP 减少 LLM 调用、token 和延迟。

## 不影响的组件

V1.3 是纯离线生成，不影响任何运行时组件：
- AgentLoop 不读取 SOP
- Verifier 不读取 SOP
- /chat 不读取 SOP
- run_eval.py 不自动生成 SOP
