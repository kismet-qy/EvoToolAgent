# EvoToolAgent 评测系统设计

## 为什么不能只看最终回答？

LLM 的最终回答是自然语言文本，具有高度灵活性。仅靠最终回答评判 Agent 行为是不充分的：

1. **回答可能"看起来正确"但执行了错误操作**。例如 Agent 可能跳过了 `calculate_refund` 直接调用 `cancel_order`，但最终回答仍包含"已退款"字样——因为 LLM 会"编造"合理回答。
2. **回答可能正确但数据库状态不一致**。Agent 可能在 policy 检查失败后仍然说"已取消"，但数据库中的订单状态未变。
3. **回答可能遗漏关键信息**。用户问"能退多少钱"，Agent 只说"可以退款"但没有给出具体金额。

评测必须同时检查：工具调用链、数据库最终状态、policy 执行结果、以及回答的内容。

## 为什么要检查数据库状态？

Agent 的核心价值是**执行操作**，而不仅是生成文本。数据库是操作结果的唯一真实来源（ground truth）。

- **写操作验证**: `cancel_order` 成功 → `orders.status` 必须变为 `cancelled`，且 `refunds` 表必须新增一条记录。
- **Policy 拦截验证**: policy 检查失败 → `orders.status` 必须保持原状（如 `active`），且 `refunds` 表不能有新增记录。
- **跨表一致性**: trace 中记录的 `policy_passed=true` + `cancel_order` 调用 → 数据库中必须有对应的状态变更。

仅检查 trace 记录是不够的，因为 trace 记录的是"Agent 认为发生了什么"，而不是"实际发生了什么"。

## Policy Checker 和 Verifier 的区别

| 维度 | Policy Checker | Verifier |
|------|---------------|----------|
| **运行时机** | Agent 执行过程中，实时拦截 | 任务执行完成后，离线校验 |
| **作用对象** | 单个工具调用（`cancel_order`） | 整个任务的完整执行过程 |
| **检查内容** | 业务规则（订单是否可退、航班是否已飞等） | 任务期望（工具调用链、数据库状态、回答内容等） |
| **失败处理** | 阻止工具执行，错误信息返回给 LLM | 记录评测失败原因，不影响 Agent 行为 |
| **设计目的** | 业务安全护栏 | 评测/回归测试 |

Policy Checker 是 Agent 的"免疫系统"，在运行时拦截非法操作；Verifier 是"审计系统"，在事后检查 Agent 是否按预期工作。两者互补。

## 各指标含义

### 任务通过率 (task_success_rate)
所有校验项（状态、工具、policy、关键词、trace、数据库一致性）全部通过的任务占比。这是最核心的综合指标。

### 最终状态准确率 (final_state_accuracy)
`expected_final_state` 与数据库实际状态匹配的任务占比。例如期望 `order_001.status == "cancelled"`，实际数据库也确实如此。

### Policy 违规率 (policy_violation_rate)
`policy_should_pass` 期望与实际 policy 结果不一致的任务占比。注意：这是"policy 执行结果与预期不一致"的比率，不是 policy 失败的比率。

### 工具精确率 (tool_precision)
`正确调用的工具数 / 实际调用的工具总数`。其中"正确"指该工具在 `must_call_tools` 或 `allowed_extra_tools` 中。衡量 Agent 是否会调用不必要的工具。

### 工具召回率 (tool_recall)
`实际调用的必须工具数 / must_call_tools 总数`。衡量 Agent 是否遗漏了必要工具。

### 工具 F1
精确率和召回率的调和平均。综合衡量工具调用的质量。

### 参数准确率 (argument_accuracy)
简化为：`must_call_tools` 全部被调用的任务占比。严格评估需要逐参数比对，但当前版本用启发式近似。

### 禁止工具规避率 (forbidden_tool_avoidance_rate)
没有调用任何 `forbidden_tools` 的任务占比。衡量 Agent 是否会违规调用被禁止的工具。

### JSON 解析失败率 (json_parse_failure_rate)
至少出现一次 JSON 解析失败的 trace 占比。反映 LLM 输出格式的稳定性。

### 超步数率 (max_step_exceeded_rate)
因达到 `MAX_AGENT_STEPS` 而失败的任务占比。反映 Agent 循环效率。

### 平均工具调用数 (average_tool_calls)
所有任务的工具调用次数平均值。用于评估 Agent 效率。

### 平均延迟 (average_latency_ms)
所有任务从开始到结束的墙钟时间平均值（毫秒），包含 LLM API 调用时间。

## 评测流程

```
加载任务 JSON
  └→ 对每条任务:
       ├─ reset_database()         清空所有数据
       ├─ seed_database(state_id)  按 initial_state_id 写入数据
       ├─ run_agent_loop()         直接调用 Agent（不走 HTTP）
       ├─ 收集 trace + steps
       ├─ verify_task_result()     Action Verifier 校验
       └─ score_task()             转为结构化分数
  └→ compute_metrics()             汇总所有指标
  └→ generate_report()             输出 JSON + Markdown
```

## 设计原则

1. **直接调用 Agent Loop，不走 HTTP**：消除网络延迟对 latency 指标的影响，确保评测结果可复现。
2. **每条任务前重置数据库**：确保任务之间完全隔离，避免状态污染。
3. **Verifier 检查数据库真实状态**：不依赖 trace 中的记录，直接查询数据库验证状态变更。
4. **指标从真实运行结果计算**：不编造、不假设，所有指标必须来自实际运行数据。
