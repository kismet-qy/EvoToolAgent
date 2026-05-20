# Performance Instrumentation (V1.2.2-A)

## 概述

V1.2.2-A 是一个**纯观测**版本，不改变任何 Agent 行为、Prompt、评测逻辑或 SOP。其唯一目的是为后续版本（V1.2.2-B Confirmation Prompt、V1.2.2-C Repeat Evaluation、V1.3 SOP 自学习）提供可靠的观测基线。

## 为什么做 SOP 前必须记录 token 和 latency

SOP（Standard Operating Procedure）自学习需要比较不同策略的成本和效率。没有 token 和 latency 数据，就无法回答：

- 某个 SOP 步骤是否减少了 LLM 调用次数？
- Prompt 修改是否增加了 token 消耗？
- 整体延迟是否在可接受范围内？

V1.2.2-A 建立的基线数据让后续版本的能量变化有据可查。

## LLM call count 为什么关键

每次 Agent 运行中的 LLM 调用次数是最重要的成本指标之一：

1. **成本直接相关** — 每次调用都是 API 费用。
2. **效率指标** — 过多调用说明 Agent 在反复纠正或探索。
3. **SOP 效果衡量** — 好的 SOP 应减少不必要的 LLM 往返。
4. **失败诊断** — 失败任务的调用次数模式与成功任务不同，可用于异常检测。

## token 字段说明

| 字段 | 含义 |
|------|------|
| `prompt_tokens` | 发送给 LLM 的输入 token 数（system prompt + 对话历史 + 工具结果） |
| `completion_tokens` | LLM 生成的输出 token 数 |
| `total_tokens` | prompt_tokens + completion_tokens |

如果 LLM API 不返回 `response.usage`，这些字段为 `None`/`N/A`，程序不会崩溃。

## failure_reasons 的必要性

`failure_reasons` 记录了每条失败任务的具体校验失败原因。这对后续版本至关重要：

1. **V1.2.2-B Confirmation Prompt** — 需要知道哪些 need_confirmation 任务因缺少确认提示而失败，才能针对性修改 prompt。
2. **V1.2.2-C Repeat Evaluation** — 需要知道哪些任务是"稳定失败"还是"偶发失败"，以及每次失败的具体原因是否一致。
3. **V1.3 SOP 自学习** — 需要按失败原因分类，识别可被 SOP 修复的系统性失败模式。

### failure_reasons 示例

- `missing required tool: cancel_order`
- `forbidden tool called: cancel_order`
- `expected order_001.status=cancelled, got active`
- `need_confirmation answer missing confirmation phrase`
- `query_only task changed database state`
- `expected keyword not matched: 确认`
- `expected keyword not matched: 不存在`
- `trace is empty`
- `database state inconsistent`

## 实现范围

- `app/core/llm.py` — `LLMResponse` dataclass + `chat_completion_with_usage()`
- `app/agent/loop.py` — `AgentRunResult`，累计 LLM 调用次数/token/latency
- `app/agent/verifier.py` — failure_reasons（已有，本版本无需修改）
- `app/eval/scorer.py` — `TaskScore` 新增所有观测字段
- `app/eval/runner.py` — 分阶段延迟记录（reset_seed / agent_run / verifier）
- `app/eval/metrics.py` — 新增汇总性能指标
- `app/eval/report.py` — Performance Metrics 表 + Failed Tasks Detail 表

## 严格禁止

本版本是纯观测版本，以下操作严格禁止：

1. 不做 SOP
2. 不做 repeat evaluation
3. 不改 prompt
4. 不改 airline_small.json
5. 不改 expected_final_state / must_call_tools / forbidden_tools
6. 不做同义词检查
7. 不重构 AgentLoop
8. 不引入 LangGraph、前端、Redis、PostgreSQL
9. 不为了提高分数改评测逻辑
