# Repeat Evaluation (V1.2.2-C)

## 为什么 LLM Agent 需要 repeat evaluation

LLM Agent 的输出具有天然的非确定性（nondeterminism）。即使使用 temperature=0，以下因素仍会导致同一任务多次运行结果不同：

1. **模型服务端的微小差异** — 不同请求可能被路由到不同的模型副本。
2. **API 层的瞬时波动** — 网络延迟、限流、超时等。
3. **上下文累积效应** — LLM 对历史对话中微小措辞差异的敏感性。
4. **工具返回顺序** — 数据库状态相同的工具调用可能因并发产生不同返回顺序。

单次评测的 pass/fail 不能完全代表 Agent 在该任务上的稳定性。repeat evaluation 通过多次独立运行同一任务，区分稳定行为和偶发行为。

## 什么是 flaky task

Flaky task（不稳定任务）是指在多次独立运行中有时通过、有时失败的任务。

- `pass_rate == 1` → **stable_pass**：每次都稳定通过
- `pass_rate == 0` → **stable_fail**：每次都稳定失败（系统性缺陷）
- `0 < pass_rate < 1` → **flaky**：不稳定，可能是 prompt 边界、模型不确定性的表现

Flaky tasks 是最值得关注的类别，因为它们暴露了系统的边界行为和不稳定性。

## 为什么每次 repeat 前必须 reset + seed

每次 repeat 运行必须从一个干净的、已知的数据库状态开始：

1. **独立性** — 上一轮运行可能修改了数据库（如取消订单），不 reset 会导致下一轮看到错误的状态。
2. **可复现性** — 只有从相同初始状态开始，多次运行的结果才有可比性。
3. **避免状态污染** — 顺序执行时，不同 repeat 之间共享数据库会相互污染。

## 为什么当前版本先顺序执行

顺序执行（非并发）的原因：

1. **数据库隔离** — SQLite 不支持高并发写入，顺序执行避免锁冲突。
2. **LLM API 限流** — 并发调用可能触发 API 限流。
3. **可调试性** — 顺序执行的日志和 trace 更容易追踪。
4. **简单可靠** — 不引入 asyncio 并发控制的复杂性。

## repeat evaluation 不负责修复

repeat evaluation 的职责是**暴露**稳定性问题，不是修复它们：

- Flaky tasks 只记录为 flaky，不在本步骤修复。
- Stable fail tasks 只记录为 stable_fail，不在本步骤修复。
- 修复属于后续版本的工作（如 V1.3 SOP 自学习）。

## 关键指标

| 指标 | 含义 |
|------|------|
| `mean_success_rate` | 各轮 success_rate 的平均值，衡量整体表现 |
| `std_success_rate` | 各轮 success_rate 的标准差，衡量轮次间波动 |
| `stable_pass_count` | 100% 通过率任务数 |
| `stable_fail_count` | 0% 通过率任务数 |
| `flaky_task_count` | 0% < 通过率 < 100% 任务数 |
