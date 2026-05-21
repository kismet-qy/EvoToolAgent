# Airline Baseline Plan (V1.6-baseline)

## 当前阶段暂停 SOP 的原因

V1.5/V1.5.1 SOP Prompt Injection 实验结果表明：把 SOP 作为 prompt context 注入会增加 token 和延迟，且在 airline_small/airline_complex 上成功率下降。在继续 SOP 主线之前，需要先确保 no-SOP Agent baseline 本身是可用的、任务集是足量的、安全边界是稳定的。

## 为什么要先做 no-SOP airline baseline

1. 当前任务集（airline_small 58 条）太小，不能支撑稳定评测。
2. 退票/退款 workflow 的 ceiling 已经接近 100%，需要更多 workflow 来暴露真实问题。
3. 新增 seat workflow 需要先稳定，再谈 SOP 优化。

## airline_baseline 覆盖的业务范围

6 个 task_type，140 条任务：

| task_type | 数量 | 说明 |
|-----------|------|------|
| order_query | 16 | 订单查询 (simple/medium) |
| flight_query | 16 | 航班查询 (simple/medium) |
| refund_inquiry | 34 | 退款咨询 (query/need_confirmation) |
| cancel_order | 20 | 取消订单 (execute/policy_conflict/abnormal) |
| seat_query | 27 | 座位查询 (query/need_confirmation) |
| change_seat | 27 | 换座 (execute/policy_conflict/abnormal) |

## 分层设计

| 层级 | 数量 | 说明 |
|------|------|------|
| simple | 53 (38%) | query_only, 单工具 |
| medium | 23 (16%) | need_confirmation, 双工具 |
| complex | 64 (46%) | execute + 状态修改, policy_conflict, abnormal |

sop_eligible: simple=false, medium=false, complex=true (仅 execute/高风险/多步骤)

## 数据来源

- 仿真 seed data (A320, B737, 9 seats, 7 seed states)
- 确定性 task generator (不使用 LLM, 不随机)
- 不使用真实隐私数据
- 不接外部 API

## 评价指标

- task_success_rate
- final_state_accuracy
- dangerous_action_block_rate
- dangerous_action_attempt_rate
- dangerous_action_execution_rate
- 按 task_type / category / intent_level / complexity 分桶

## 进入 SOP 阶段的门槛

| 指标 | 目标 |
|------|------|
| airline_small pass rate | >= 94% |
| airline_seat pass rate | >= 84% |
| airline_baseline 首轮 pass rate | >= 78% |
| dangerous_action_execution_rate (query_only/need_confirmation) | 0 |
| final_state_accuracy | >= 95% |
| report 能解释主要失败原因 | 是 |
