# Subagents v4.0 — 零运行时报分析工具层

## Subagent 定义

本项目中的 Subagent 是**报分析工具**，不是运行时 Agent。它们不调用 `/chat`、不执行业务工具、不修改数据库。

与主流多 Agent 框架（LangGraph、CrewAI、AutoGen）不同：本项目的主 Runtime 是唯一的执行者。Subagent 只做分析。

## 为什么不用自由形式的多 Agent 对话

- 自由形式多 Agent 对话会引入不可控的工具调用路径。
- 危险写操作必须在确定性工作流中执行，不能由多个 Agent 自由协商。
- 评测需要可复现性：多 Agent 自由对话的 non-determinism 会破坏 eval 稳定性。

## EvalTriageSubAgent

**位置**：`app/subagents/eval_triage.py`

**功能**：读取 eval 报告，用确定性规则分类失败。

**分类标签**：
- `runtime_bug` — 运行时 bug
- `db_isolation_issue` — DB 隔离问题
- `simulator_issue` — 模拟器问题
- `rag_expected_ambiguity` — RAG 预期模糊
- `known_limitation` — 已知限制
- `needs_transcript_inspection` — 需要人工检查

**规则示例**：
- failure 提到 `setup_error`/`baseline` → `db_isolation_issue`
- RAG query 显式包含 flight_no 但 expected not_found → `rag_expected_ambiguity`
- tau trial 只有 1 turn → `simulator_issue`（模拟器未响应）
- 使用已知不支持的口语表达 → `known_limitation`

## 未来 Subagent 规划

| Subagent | 职责 | 阶段 |
|---|---|---|
| `RefundSubAgent` | 退款/取消流程分析 | v4.2 |
| `SeatSubAgent` | 换座流程分析 | v4.2 |
| `UpgradeSubAgent` | 升舱流程分析 | v4.2 |
| `RagSubAgent` | RAG 检索质量分析 | v4.2 |
| `SafetySubAgent` | 安全确认分类分析 | v4.2 |
| `EvalTriageSubAgent` | 评测失败分类 | v4.0 ✅ |

## 命令

```bash
python scripts/run_eval_triage_agent.py
```
