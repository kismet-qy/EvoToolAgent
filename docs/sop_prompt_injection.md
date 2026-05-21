# SOP Prompt Injection (V1.5)

## 概述

V1.5 让 Agent 在评测运行时可以读取 SOP Memory，检索相关 SOP，并把简洁 SOP Context 注入 Agent prompt，辅助 LLM 决策。

**SOP 是 advisory context（建议性上下文），不是强制执行计划。**

## 为什么 SOP 是 advisory 而非 prescriptive

1. **Policy Checker 优先** — 如果 SOP 建议调用 cancel_order 但 Policy 不允许，Policy 必须拒绝。
2. **用户意图优先** — need_confirmation 场景即使 SOP 命中，也不能直接调用 cancel_order。
3. **工具结果优先** — 如果工具返回"订单不存在"，SOP 中的后续步骤可能不再适用。
4. **通用性** — SOP 是过去成功轨迹的平均模式，不能覆盖所有边缘情况。

## 为什么这一步不一定降低 token 和延迟

SOP Context 会向 prompt 注入额外文本（约 200-500 tokens），增加 prompt_tokens。在某些场景下：

- **正面**：LLM 看到清晰的工具序列建议，可能减少探索性调用。
- **负面**：额外的 prompt tokens 直接增加 token 消耗。

真正降低 LLM 调用次数需要 V1.6 SOP-guided Executor（让系统直接按 SOP 执行工具，跳过 LLM 的 tool_call 决策）。

## 架构

```
Task → Query Builder → SOPSearchQuery
                          ↓
                    SOPMemory.retrieve()
                          ↓
                      SOPMatch[]
                          ↓
                    Context Builder → sop_context (string)
                          ↓
                    AgentLoop (system prompt + sop_context)
```

## SOP Context 格式

```
## Reference SOPs (Advisory Only)
SOPs below are advisory examples from previous successful traces.
Do not blindly follow SOPs.
Policy Checker, user intent, and tool results override SOPs.
Do not call state-changing tools for query_only or need_confirmation tasks.

SOP 1: sop_airline_cancel_order_execute_9c219ac2
  task_type: cancel_order
  intent_level: execute
  tool_sequence: get_order_info → calculate_refund → cancel_order
  forbidden_tools: N/A
  response_obligations: N/A
  success_count: 12
```

## 运行方式

```bash
# 无 SOP（默认）
python scripts/run_eval.py --tasks data/eval_tasks/airline_small.json

# 启用 SOP Prompt Injection（V1.5.1 默认 top_k=1）
python scripts/run_eval.py --tasks data/eval_tasks/airline_small.json \
    --use-sop --sop-memory data/sop_memory/airline_sop_memory.json

# 对比：top_k=2
python scripts/run_eval.py --tasks data/eval_tasks/airline_small.json \
    --use-sop --sop-memory data/sop_memory/airline_sop_memory.json --sop-top-k 2
```

## V1.5.1 修正（Retrieval Precision）

V1.5 初版存在两个问题：
1. **category 未参与检索** — `build_sop_query_from_task()` 被调用时 `category=None`，导致 policy_conflict/abnormal/normal/boundary 之间检索不够精确。
2. **top_k 过大** — 默认 `top_k=2`，每条任务注入两条 SOP，prompt 过长（额外 400-800 tokens），可能干扰 LLM 决策。

V1.5.1 修正：
- `category` 从 task_id 前缀推断后传入 query
- 默认 `top_k` 改为 1，只注入最高分 SOP

## SOP Prompt Metrics

启用 SOP 时，报告新增 SOP Prompt Metrics 表：

| 指标 | 含义 |
|------|------|
| SOP Enabled | 是否启用 SOP |
| SOP Usage Rate | 使用 SOP 的任务比例（应为 100%） |
| Average SOP Matches | 平均每条任务匹配的 SOP 数量 |

## 与后续版本的边界

- **V1.5** — 只注入 SOP context，LLM 自主决策（本步骤）
- **V1.6** — SOP-guided Executor，系统按 SOP 执行工具，减少 LLM 往返
