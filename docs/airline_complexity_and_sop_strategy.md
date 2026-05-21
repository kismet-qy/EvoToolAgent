# Airline Complexity and SOP Strategy (V1.6-pre)

## 为什么 V1.5/V1.5.1 在 airline_small 上验证 SOP 不合理

V1.5 和 V1.5.1 的 SOP Prompt Injection 实验在 airline_small (58 tasks) 上进行，但该数据集存在结构性偏差：

1. **大量简单任务** — airline_small 中 query_only 任务 12 条、单工具查询任务 ~15 条，这些任务的 No-SOP 基线已接近 100% 通过。
2. **SOP 对简单任务只有负面作用** — 注入额外 prompt text 增加 token 和 latency，且 prompt 变长可能导致 LLM 注意力分散。
3. **天花板效应** — 当 No-SOP 基线接近满分时，SOP 没有改进空间，只能观测到干扰导致的下降。

## 真实系统的三层路由

生产级 Agent 系统应根据任务复杂度进行路由：

| 层级 | 复杂度 | SOP | 策略 |
|------|--------|-----|------|
| Fast Path | simple | No | 单工具查询，最快的 LLM 调用 |
| Normal | medium | No | 标准 AgentLoop，2 个工具以内 |
| SOP-eligible | complex | Yes | 多步骤、状态修改、高危操作 |

### simple 判定
- intent_level == query_only
- 不涉及状态修改
- must_call_tools <= 1

### complex 判定（满足任一）
- intent_level == need_confirmation
- execute + must_call 含状态修改工具
- category in (policy_conflict, abnormal, boundary)
- must_call_tools >= 3
- forbidden_tools 含状态修改工具
- message 包含条件式/模糊式表达

## SOP 的正确验证对象

SOP 的价值应该在以下类型任务上验证：

- **多步骤** — 3 个以上工具调用
- **状态修改** — 涉及 cancel_order 等危险操作
- **policy conflict** — 政策不允许时 Agent 必须正确拒绝
- **need_confirmation** — 未确认时不能执行
- **abnormal** — 订单不存在、已取消、不可退款等异常状态
- **conditional request** — 用户使用条件式表达（如果、合适的话、先看看）

## 当前 V1.6-pre 做什么

1. 新增 `airline_complex.json` — 32 条复杂任务（全部 complexity=complex, sop_eligible=True）
2. 新增 `app/eval/complexity.py` — 规则复杂度分类器
3. 默认 SOP 只注入 sop_eligible 任务
4. 按 complexity 分桶报告指标
5. 支持 `--sop-all-tasks` 恢复全量注入（用于 ablation 对比）

## 当前 V1.6-pre 不做什么

- 不做 SOP-guided Executor（那是 V1.6）
- 不做改签/座位/行李工具（那是 V1.8）
- 不做真实航司数据
- 不做全量 SOP 注入（默认禁用 simple/medium 的 SOP）

## 后续路线

| 版本 | 内容 |
|------|------|
| V1.6 | SOP-guided Executor — 只作用于 complex/sop_eligible 任务 |
| V1.7 | SOP Ablation — 分 simple/complex 看 No-SOP vs SOP Prompt vs SOP Executor |
| V1.8 | 航空 Workflow 扩展 — 改签、座位、行李 |
| V1.9 | Hard Set — 口语、模糊、政策冲突、多轮确认 |
| V2.0 | Benchmark Alignment — 对齐公开航空 benchmark |
