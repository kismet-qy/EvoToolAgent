# EvoToolAgent

一个基于 LLM 的航空公司客服助手 Agent，支持多轮工具调用（查询订单、计算退款、取消订单）及 Policy 检查。

## 快速开始

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务器
uvicorn app.main:app --host 127.0.0.1 --port 8000

# 运行 demo
python scripts/run_demo.py
```

## 评测

```bash
# 运行完整评测（50 条任务，覆盖正常/冲突/查询/异常场景）
python scripts/run_eval.py --tasks data/eval_tasks/airline_small.json
```

输出：
- `data/eval_reports/airline_small_report.json` — 机器可读的完整报告
- `data/eval_reports/airline_small_report.md` — 人类可读的 Markdown 报告

### 评测任务分布

| 类别 | 数量 | 说明 |
|------|------|------|
| Normal (N) | 15 | 正常取消退款流程 |
| Policy Conflict (P) | 15 | flight_departed / non_refundable / already_cancelled |
| Query (Q) | 10 | 仅查询不操作 |
| Abnormal (A) | 10 | 订单不存在 / 空消息 / 重复取消 |

### 评测指标

| 指标 | 说明 |
|------|------|
| task_success_rate | 综合通过率 |
| final_state_accuracy | 数据库最终状态匹配率 |
| policy_violation_rate | Policy 结果与预期不一致率 |
| tool_precision / recall / f1 | 工具调用精确率/召回率/F1 |
| forbidden_tool_avoidance_rate | 禁止工具规避率 |
| json_parse_failure_rate | JSON 解析失败率 |
| average_latency_ms | 平均延迟 |

详细设计文档见 [docs/eval_design.md](docs/eval_design.md)。

## 项目结构

```
app/
├── agent/         # Agent 循环、工具执行、Policy Checker、Verifier
├── api/           # FastAPI 路由 (/chat, /tools/call, /traces)
├── core/          # LLM 客户端、配置
├── eval/          # 评测框架 (runner, metrics, report)
├── schemas/       # 请求/响应模型
├── storage/       # 数据库模型、种子数据
└── tools/         # 业务工具 (user, order, flight, refund)
data/
├── eval_tasks/    # 评测任务集
└── eval_reports/  # 评测报告输出
scripts/
├── run_demo.py    # Demo 客户端
├── run_eval.py    # 评测入口
└── init_db.py     # 独立初始化数据库
```
