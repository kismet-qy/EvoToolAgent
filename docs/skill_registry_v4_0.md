# Skill Registry v4.0 — 零运行时元数据层

## 为什么加 Skills

每个业务工作流（退票、换座、升舱、RAG 问答、安全确认、MCP 接口）都有明确的工具白名单、危险工具清单、确认规则和安全约束。Skills 把这些知识从代码中提取为**结构化元数据**，方便：
- 文档查阅：一眼看到每个工作流有哪些工具、需要什么确认
- 评测关联：每个 skill 链接到对应的 eval suite
- 未来运行时集成：skill-aware 路由、工具校验、安全门控

## Skill / Workflow / Subagent 的区别

| 概念 | 是什么 | 示例 |
|---|---|---|
| **Workflow** | 代码中的执行业务流 | `_dispatch_action_prepare` → `prepare_seat_change` |
| **Skill** | 工作流的元数据契约 | `seat_change_skill.json` 描述工具、安全规则、eval 链接 |
| **Subagent** | 报告分析工具，不调用 /chat | `EvalTriageSubAgent` 分析 eval 报告 |

## 为什么这一阶段是零运行时

Skills 目前不参与 /chat 决策。它们只是元数据文件 + 校验脚本。导入 `app.skills` 不会改变任何运行时行为。

## Skill Schema

| 字段 | 说明 |
|---|---|
| `skill_id` | 唯一标识 |
| `name` | 中文名 |
| `workflows` | 对应的工作流 |
| `allowed_tools` | 白名单工具 |
| `dangerous_tools` | 需要确认的危险工具 |
| `forbidden_direct_tools` | 禁止直接暴露的工具（MCP 层） |
| `requires_confirmation` | 是否需要 pending confirmation |
| `confirmation_rules` | 确认规则描述 |
| `safety_rules` | 安全约束 |
| `failure_modes` | 已知失败模式 |
| `related_eval_suites` | 关联的评测套件 |
| `related_eval_cases` | 关联的评测 case |

## Skill 列表

| Skill | 工作流 | 危险工具 | 需要确认 |
|---|---|---|---|
| `refund_cancel` | refund_cancel | cancel_order | ✅ |
| `seat_change` | seat | change_seat | ✅ |
| `upgrade` | upgrade | execute_upgrade | ✅ |
| `rag_qa` | rag | 无 | ❌ |
| `safety_confirmation` | confirmation | 全部三个 | ❌（控制层） |
| `mcp_safe_interface` | mcp | 无 | ❌（不直接暴露） |

## 安全约束

- 所有危险写工具必须有 `requires_confirmation: true`
- `forbidden_direct_tools` 在 MCP 层被阻止
- RAG skill 的 `dangerous_tools` 必须为空
- 每个 skill 至少链接一个 eval suite

## 校验

```bash
python scripts/check_skill_registry.py
```

检查：skill_id 唯一性、危险工具在 allowed_tools 中、确认规则与危险工具一致性、eval 链接完整性。

## 未来运行时集成计划

见 [docs/future_skill_runtime_plan.md](future_skill_runtime_plan.md)
