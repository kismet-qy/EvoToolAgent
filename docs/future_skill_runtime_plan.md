# Future Skill Runtime Integration Plan

## v4.0 — Skill Registry（当前阶段）

- 元数据契约：技能、工具、安全规则、eval 链接
- 校验脚本：`check_skill_registry.py`
- 零运行时影响
- EvalTriageSubAgent：确定性评测分类

## v4.1 — Skill-aware Trace

- 在 trace 中添加 `selected_skill` 字段（仅记录，不改变决策）
- 与当前 route/workflow 对比
- 零行为变更

## v4.2 — Skill-aware Router Shadow Mode

- 基于 skill spec 的 `trigger_examples` 和 `workflows` 预测应选技能
- Shadow 模式下与真实 route/workflow 对比
- 报告 mismatch
- 零行为变更

## v4.3 — Skill-guided Runtime

- 使用 skill 约束验证工具调用
- `allowed_tools` 白名单检查
- `dangerous_tools` 确认检查
- RAG skill 验证不调用危险工具
- 仍然不允许 LLM 直接执行危险写操作

## v4.4 — SOP Skill Memory

- 成功 trace 汇总为 SOP（标准操作流程）
- SOP 检索匹配相似任务
- 用 eval suite 与 baseline 对比
- 评估 SOP 引导的效果
