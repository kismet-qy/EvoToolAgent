# Unit Tests v4.2 — 纯逻辑单元测试层

## 为什么加单元测试

项目目前主要依赖集成测试/eval 套件来验证正确性。但核心纯逻辑模块（输入归一化、确认分类、对话状态、意图路由）缺乏独立的单元测试覆盖，使得后续重构 `airline_runtime.py` 风险较高。

单元测试与 eval 套件的区别：

| 维度 | 单元测试 | Eval 套件 |
|---|---|---|
| 执行速度 | < 1s | 数十秒到数分钟 |
| 依赖 | 无（纯 Python） | DB、LLM API、Redis |
| 覆盖粒度 | 函数级 | 端到端流程 |
| 用途 | 重构安全网 | 功能回归 |

## Modules Covered

| 模块 | 测试文件 | 测试数 |
|---|---|---|
| 确认分类 | `test_confirmation_classifier.py` | ~25 |
| 对话状态 | `test_dialogue_state.py` | ~12 |
| 会话状态 | `test_session_state.py` | ~12 |
| 输入归一化 | `test_input_normalizer.py` | ~20 |
| 意图路由 | `test_intent_router.py` | ~10 |

## 关键安全回归覆盖

- 问候语（你好/谢谢/在吗）永远不会被分类为确认
- 弱确认仅在 `dialogue_focus=pending_confirmation` 时执行
- RAG 插话后弱确认被阻止
- 焦点匹配动作确认：退票匹配 refund，换座匹配 seat
- pending expiration 确定性计算
- `clear_pending_action` 不产生 KeyError
- `set_pending_action_with_focus` 原子设置
- 订单号归一化（order001 → order_001）
- 无效订单不回退

## 如何运行

```bash
python -m pytest tests/unit -q
```
