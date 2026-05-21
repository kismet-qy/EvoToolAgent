# Airline Domain Foundation (V1.6-base)

## 为什么不能只靠退票任务验证 SOP

V1.6-pre 生成的 airline_complex.json 虽然标记为 complex，但大量任务只是退票话术增强：
- 许多任务的 must_call_tools 只有 calculate_refund 或 get_order_info
- 平均工具调用数仅约 2.2
- 没有真实座位、换座策略、座位属性等业务对象
- 因此它不足以验证 SOP 在多 workflow、多工具链场景下的价值

## 当前新增的航空仿真业务对象

| 模型 | 说明 |
|------|------|
| Passenger | 乘客信息：name, age, is_exit_row_eligible |
| Aircraft | 飞机型号：model, seat_layout |
| Seat | 座位配置：seat_no, cabin_class, is_window, is_aisle, is_exit_row, is_premium, is_blocked |
| FlightSeat | 航班座位状态：flight_id, seat_no, status(available/occupied/blocked), occupied_by_order_id |
| Order (扩展) | 新增 current_seat, cabin_class, passenger_id |

## 座位查询/换座 workflow

### get_seat_map

输入 flight_id 或 order_id，返回完整座位图：
- 可用座位列表 (available)
- 已占用座位列表 (occupied)
- 已锁定座位列表 (blocked)
- 每个座位的属性 (window/aisle/exit_row/premium/cabin_class)

### change_seat

输入 order_id + target_seat，修改数据库中的当前座位。**必须经过 Policy Checker**。

## change_seat Policy

| 条件 | 拒绝原因 |
|------|----------|
| 订单不存在 | order_not_found |
| 订单状态不是 active | order_not_active |
| 航班已起飞 | flight_departed |
| 目标座位不存在 | seat_not_found |
| 目标座位被占用 | seat_occupied |
| 目标座位被锁定 | seat_blocked |
| 乘客不符合 exit row 条件 | exit_row_not_eligible |
| 普通舱换 premium | premium_seat_not_allowed |

## airline_seat 任务集设计

32 条任务，覆盖 5 个场景：

| 场景 | 数量 | complexity | intent |
|------|------|------------|--------|
| A. seat_query_simple | 8 | simple/medium | query_only/need_confirmation |
| B. seat_change_execute_normal | 6 | complex | execute |
| C. seat_need_confirmation | 6 | medium/complex | need_confirmation |
| D. seat_policy_conflict | 6 | complex | execute |
| E. seat_abnormal | 6 | medium/complex | execute |

复杂度分布：simple ~5, medium ~10, complex ~17。

## 后续 SOP 验证策略

SOP 验证必须基于真实多 workflow，而不是退票话术增强。airline_seat 将作为第二个真实 workflow，与退票 workflow 一起构成 multi-workflow 评测基础。
