# SOP Memory Storage and Retrieval (V1.4)

## 概述

V1.4 把 V1.3 生成的 SOP candidates 组织成可持久化、可加载、可检索的 SOP Memory。这一步只做存储与检索，不让 Agent 使用 SOP。

## 为什么第一版不用 embedding / vector db

1. **数据规模小** — 当前 18 个 SOP candidates，规则检索足够快且足够准。
2. **可解释性** — 规则打分（domain +2, task_type +3, intent_level +3, category +2, tool_sequence +4）的 match_reasons 清晰可审计。
3. **零依赖** — 不需要额外的向量数据库或 embedding 服务。
4. **可迭代** — 规则检索建立了检索接口（SOPSearchQuery → SOPMatch），后续版本可替换为语义检索而不改接口。

## SOPSearchQuery

检索查询，字段均可选（None 表示不参与匹配）：

| 字段 | 类型 | 说明 |
|------|------|------|
| domain | str | 域过滤（必匹配） |
| task_type | str\|None | 任务类型 |
| intent_level | str\|None | 意图级别 |
| category | str\|None | 任务类别 |
| tool_sequence | list[str]\|None | 工具序列 |
| top_k | int | 最大返回数 |

## SOPMatch

检索匹配结果：

| 字段 | 类型 | 说明 |
|------|------|------|
| sop | SOPCandidate | 匹配的 SOP |
| score | float | 匹配分数 |
| match_reasons | list[str] | 命中原因列表 |

## 规则打分逻辑

| 条件 | 加分 | 说明 |
|------|------|------|
| domain 匹配 | +2 | 必须匹配（否则跳过） |
| task_type 匹配 | +3 | 任务类型相同 |
| intent_level 匹配 | +3 | 意图级别相同 |
| category 匹配 | +2 | 类别相同 |
| tool_sequence 完全一致 | +4 | 工具序列完全相同 |
| tool_sequence 前缀匹配 | +2 | query 的工具序列是 SOP 工具序列的前缀 |

**过滤规则**：
- domain 如果传入则必须匹配，不匹配的直接跳过
- score <= 0 的不返回
- 按 score 降序排序
- 截断到 top_k 条

## 使用方式

### 构建 SOP Memory

```bash
python scripts/build_sop_memory.py --candidates data/sop_candidates/airline_small_sop_candidates.json
```

### 检索 SOP

```bash
# 搜索取消订单 SOP
python scripts/retrieve_sop.py --memory data/sop_memory/airline_sop_memory.json \
    --task-type cancel_order --intent-level execute --category normal --top-k 3

# 搜索退款咨询 + need_confirmation SOP
python scripts/retrieve_sop.py --memory data/sop_memory/airline_sop_memory.json \
    --task-type refund_inquiry --intent-level need_confirmation --top-k 3

# 按工具序列前缀搜索
python scripts/retrieve_sop.py --memory data/sop_memory/airline_sop_memory.json \
    --tool-sequence get_order_info,calculate_refund --top-k 5
```

## 不影响运行时

V1.4 是纯离线存储和检索：
- AgentLoop 不读取 SOP memory
- Verifier 不读取 SOP memory
- /chat 不读取 SOP memory
- run_eval.py 不自动加载 SOP memory

## 后续版本规划

- **V1.5** — SOP Prompt Injection 实验（评估 SOP 对 prompt 的影响）
- **V1.6** — SOP-guided Executor（在 Agent loop 中使用 SOP 减少 LLM 调用）
