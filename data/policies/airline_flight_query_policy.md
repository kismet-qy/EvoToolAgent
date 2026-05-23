# 航班查询政策

## 查询能力

- 航班查询是只读操作
- 不需要用户确认
- 不需要 pending_action
- 回答仅来自数据库字段，不编造实时状态

## 查询方式

- 按订单号查询：提供 order_id，系统自动查找关联航班
- 按航班号查询：提供 flight_no，直接查询航班信息
- 按航班 ID 查询：提供 flight_id，直接查询

## 可查询字段

- flight_no：航班号
- origin/destination：起降地
- departure_time/arrival_time：计划起降时间
- status：航班状态（scheduled/departed/arrived/cancelled/delayed）
- delay_minutes：延误分钟数
- terminal/gate：航站楼/登机口
- aircraft_type：机型
