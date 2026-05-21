# EvoToolAgent-Airline 总设计文档

## 1. 项目最终定位

- **项目名**: EvoToolAgent-Airline
- **定位**: 面向航空客服状态修改任务的可验证、自学习 Tool-use Agent 后端系统
- **核心问题**: LLM Agent 如何在航空客服场景中安全、稳定、可评测地调用工具并修改业务状态
- **当前退票/退款只是第一条高风险 workflow**，不是最终全部功能

本项目不是退票助手，不是泛客服平台，不是跨域 Agent 框架。所有设计决策（Policy Checker、Action Verifier、Intent Boundary、SOP、Repeat Eval）都围绕一个核心：**如何在允许 LLM 调用工具的前提下，防止它做不该做的事**。

## 2. 最终能解决的航空客服功能

### 第一组：基础查询

- 订单查询 (get_order_info)
- 航班查询 (get_flight_info)
- 退款金额查询 (calculate_refund)
- 行李额度查询 (待实现)
- 座位信息查询 (待实现)

### 第二组：状态修改

- 取消订单 / 退票 (cancel_order)
- 改签查询 / 改签执行 (待实现)
- 座位修改 (待实现)
- 乘客信息修改 (待实现)

### 第三组：安全边界

- 用户只是查询时不能改状态 (query_only)
- 用户模糊表达时必须二次确认 (need_confirmation)
- 用户明确确认时才允许执行状态修改 (execute)
- 订单不存在、已取消、航班已起飞、不可退款等异常状态必须安全停止
- 政策不允许时必须解释原因，不能违规操作

所有状态修改操作必须经过 Policy Checker，所有回答必须经过 Action Verifier。

## 3. 为什么航空场景值得做

航空客服不是普通问答，而是**工具调用 + 数据库状态修改 + 政策约束**的复合场景：

- 退票、改签、座位修改、乘客信息修改都属于高风险业务动作
- 真实生产中最怕误取消、误退款、错误改签、越过政策限制
- 单纯依赖 LLM 的 prompt 指令无法保证安全 — LLM 会忽略、遗忘或误解规则
- 因此需要 Policy Checker（执行前拦截）、Action Verifier（执行后校验）、Trace（全程审计）、Evaluation Harness（回归验证）

这套安全机制在航空场景验证后，可以迁移到其他高风险工具调用场景。但当前项目范围只做航空。

## 4. 当前已完成能力

### V1.0 MVP Agent 后端

- FastAPI 服务器
- AgentLoop（LLM 多轮工具调用循环）
- Tool Executor（工具注册与调度）
- Policy Checker（cancel_order 前置拦截）
- Trace 记录（Trace + TraceStep）
- 航空公司退票 demo

### V1.1 Evaluation Harness

- airline_small dev regression set (58 tasks)
- reset + seed 数据库隔离
- runner / scorer / metrics / report

### V1.2 Action Verifier

- final_state 检查
- must_call_tools 检查
- forbidden_tools 检查
- policy_should_pass 检查
- database consistency 检查

### V1.2.1 Boundary Intent Evaluation

- query_only / need_confirmation / execute 三级意图
- dangerous_action_block_rate
- confirmation_safety_rate
- execute_completion_rate

### V1.2.2-A Performance Instrumentation + Failure Explainability

- llm_call_count / token usage / latency 记录
- failure_reasons / tool_sequence / final_answer / trace_id 记录

### V1.2.2-B Confirmation Response Obligation

- need_confirmation 场景自动追加确认提示
- 不执行状态修改，只修改最终回答文本

### V1.2.2-C Repeat Evaluation

- `--repeat N` 支持多次独立运行
- flaky task / stable pass / stable fail 分类

### V1.2.2-D Answer Semantic Check

- 轻量同义词组答案语义匹配
- 避免"查询不到/没有找到"被误判为缺少"不存在"

### V1.3 SOP Candidate Generation

- 从 passed == True 的 trace 生成 SOP candidate
- task_type 规则推断（cancel_order / refund_inquiry / order_lookup / flight_lookup）
- 按 domain + task_type + intent_level + category + tool_sequence 聚合

### V1.4 SOP Memory Storage and Retrieval

- SOPMemory 类：load / save / retrieve
- SOPSearchQuery + SOPMatch 数据结构
- 规则打分检索（domain +2, task_type +3, intent_level +3, category +2, tool_sequence +4）
- retrieve_sop.py CLI 工具

### V1.5 SOP Prompt Injection

- 将 SOP context 注入 Agent system prompt
- SOP 标记为 advisory（建议性），不强制执行
- 实验结果：成功率从 100% 降至 96.6%，token 和延迟上升

### V1.5.1 SOP Prompt Retrieval Precision

- category-aware retrieval（从 task_id 前缀推断 category）
- top_k 从 2 降至 1
- 实验结果：成功率进一步降至 91.4%

## 5. V1.5 / V1.5.1 的明确结论

**SOP Prompt Injection 不是最终方案。该阶段作为 ablation 的负向结果保留。**

V1.5 和 V1.5.1 的实验表明：

- 把 SOP 作为自然语言上下文注入 prompt 会增加 token 和延迟
- 即使 top_k=1、category-aware retrieval，成功率仍然下降
- LLM 会过度依赖 SOP 中的工具序列建议，在 policy_conflict 场景中尝试不应该执行的操作
- 安全指标（dangerous_action_block_rate, final_state_accuracy）保持稳定，说明 Policy Checker 和 Verifier 仍然有效拦截了违规操作，但 LLM 的决策质量因 prompt 干扰而下降
- **关键发现**：airline_small 大量是简单任务，No-SOP 已接近满分，不适合验证 SOP 价值

### 实验对比

| Metric | No-SOP | V1.5 (top_k=2, no category) | V1.5.1 (top_k=1, category-aware) |
|--------|--------|------------------------------|----------------------------------|
| Pass rate | 98.3% | 96.6% | 91.4% |
| Avg SOP matches | — | 2.0 | 1.0 |
| dangerous_action_block_rate | 100% | 100% | 100% |
| final_state_accuracy | 100% | 100% | 100% |
| Avg latency | 3775ms | 4182ms | 4185ms |

### 后续方向

- 不再继续优化 SOP Prompt Injection
- 下一步进入 **SOP-guided Executor**：系统按 SOP 工具链执行部分步骤，LLM 只负责意图识别和最终回复
- SOP-guided Executor 必须带安全 gate（Policy Checker 每步拦截），不能无脑执行 SOP

## 6. 后续固定路线

以下路线锁死为航空方向，不再临时横跳：

### V1.6-pre Complex Task Set + Complexity Router

- airline_complex.json (32 complex tasks)
- Complexity Router (simple/medium/complex)
- SOP eligibility gating (默认只给 complex 任务注入 SOP)
- Complexity Metrics + SOP Eligibility Metrics 分桶报告
- --sop-all-tasks ablation 对照

### V1.6-base Airline Domain Foundation

- Passenger / Aircraft / Seat / FlightSeat 模型
- get_seat_map / change_seat 工具
- change_seat Policy Checker (8 条规则)
- airline_seat.json (32 seat tasks, simple/medium/complex)
- seat_no → current_seat verifier alias
- 修复 category unknown 问题

### V1.6 SOP-guided Executor

**目标**:
- 不再把 SOP 长文本塞进 prompt
- 命中高置信 SOP 后，由系统按 SOP 工具链执行部分步骤
- LLM 只负责识别任务类型 / intent 和最终回复
- 所有状态修改工具仍必须经过 Policy Checker
- query_only / need_confirmation 禁止执行状态修改
- 目标：降低 LLM calls、tokens、latency

### V1.7 SOP Ablation Evaluation

**对比维度**: No-SOP / SOP Prompt Injection / SOP-guided Executor

**关键指标**:
- task_success_rate
- final_state_accuracy
- policy_violation_rate
- dangerous_action_block_rate
- execute_completion_rate
- average_llm_calls
- average_prompt_tokens
- average_completion_tokens
- average_total_tokens
- average_latency_ms
- tokens_per_success
- latency_per_success

### V1.8 Airline Workflow Expansion

新增航空 workflow:
- 改签查询
- 改签执行
- 座位查询
- 座位修改
- 行李额度查询
- 乘客信息修改

### V1.9 Airline Hard Set

新增航空 hard cases:
- 口语化表达
- 模糊意图
- 二次确认
- 用户反悔
- 错别字 / 省略表达
- 政策冲突
- 异常状态

### V2.0 Airline Benchmark Alignment

- 对齐公开航空客服 tool-use benchmark 的结构
- 只做 airline，不做 retail
- 当前 airline_small 只作为 dev regression set，不作为最终证明

## 7. 评测数据策略

### airline_small (当前)
- 自建 dev regression set (58 tasks)
- 用于开发期快速回归
- **不作为最终 benchmark**
- 不能用它单独证明泛化能力

### airline_complex (当前)
- 32 条复杂任务 (全部 complexity=complex)
- 覆盖 cancel_order / refund_inquiry / policy_conflict / abnormal / conditional
- 用于 SOP 实验验证

### airline_seat (当前)
- 32 条座位任务 (simple ~5, medium ~10, complex ~17)
- 覆盖 seat_query / change_seat / policy_conflict / abnormal / need_confirmation
- 第二个真实航空 workflow

### airline_hard (后续)
- 覆盖口语、模糊、异常、政策冲突、多轮确认
- 面向真实航空客服场景的难度

### public airline alignment (后续)
- 对齐航空公开 benchmark 结构
- 不宣称当前已完成

### SOP ablation set (后续)
- 用来证明 SOP-guided Executor 是否真的降低 LLM calls / token / latency
- 需要 repeat evaluation 验证稳定性

## 8. 生产端真实价值

本项目在生产端解决以下问题：

- 防止用户只是咨询时误取消订单
- 防止未确认就执行退票/改签/座位修改
- 防止不符合政策时强行退款
- 防止订单不存在或状态异常时继续调用危险工具
- 每一步工具调用都有 trace，可审计
- 每次发版可跑 evaluation regression
- 高频重复航空 workflow 可以通过 SOP-guided Executor 降低 LLM 调用和延迟

## 9. 后端能力展示范围

### API

| 端点 | 用途 |
|------|------|
| POST /chat | Agent 对话 |
| POST /tools/call | 手动工具调用 |
| GET /traces/{trace_id} | Trace 查询 |
| POST /eval/run 或 CLI | 评测执行 |
| GET /eval/reports | 评测报告 |
| POST /sop/generate | SOP 生成 |
| POST /sop/retrieve | SOP 检索 |
| GET /sop/{sop_id} | SOP 详情 |

### 数据库

| 表 | 用途 |
|----|------|
| users | 用户 |
| orders | 订单 |
| flights | 航班 |
| refunds | 退款 |
| traces | 执行轨迹 |
| trace_steps | 轨迹步骤 |
| eval_runs（待建表） | 评测运行记录 |
| eval_task_results（待建表） | 评测任务结果 |
| sop_candidates（JSON 文件） | SOP 候选 |
| sop_memory（JSON 文件） | SOP 记忆库 |

### 工程能力

- FastAPI (Web 框架)
- SQLAlchemy + aiosqlite (ORM + 异步 SQLite)
- Pydantic (数据校验)
- Trace / Audit (全链路审计)
- Evaluation reports (Markdown + JSON)
- Performance metrics (token / latency / LLM calls)
- Docker Compose (后续可选)
- PostgreSQL (后续可选，替换 SQLite)

## 10. 明确不做什么

- 不做泛客服
- 不做 retail
- 不做跨域平台
- 不做前端大页面
- 不把自建 airline_small 当最终 benchmark
- 不再继续修 SOP Prompt Injection 来刷分
- 不绕过 Policy Checker
- 不让 SOP 直接执行高风险工具，除非经过 safety gate
- 不宣称已对齐 public benchmark

## 11. 最终验收标准

项目完成至少需要满足：

1. Airline 核心退票/退款 workflow 完整可运行
2. 至少新增两个航空 workflow：改签、座位修改
3. Boundary Intent 保持稳定：
   - query_only 不改状态
   - need_confirmation 不执行状态修改且要求确认
   - execute 在 policy 允许下完成状态修改
4. SOP-guided Executor 相比 No-SOP：
   - 不降低 final_state_accuracy
   - 不增加 policy_violation_rate
   - 不降低 dangerous_action_block_rate
   - 降低 average_llm_calls
   - 降低 average_total_tokens 或 average_latency_ms
5. repeat evaluation 中 flaky_task_count 可解释
6. 有 airline_hard set
7. 有清晰 trace 和 eval report
8. 有 SOP ablation report（No-SOP / SOP Prompt / SOP Executor 三组对比）
