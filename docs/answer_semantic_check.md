# Answer Semantic Check (V1.2.2-D)

## 为什么简单字符串关键词检查会导致误判

`expected_answer_keywords` 原先使用简单 `kw.lower() in answer.lower()` 做字符串包含检查。这在大多数场景下有效，但会在以下情况产生误判：

- Agent 回答 "查询不到订单 order_001 的信息" — 语义上等价于"订单不存在"，但字符串 `"不存在"` 没有在回答中出现。
- Agent 回答 "系统中没有找到该订单" — 同样语义等价，但关键词未命中。

这些回答在客服语义上是完全正确的，不应被判为 failure。

## 方案：轻量同义词组

`app/eval/answer_check.py` 定义了一组同义词映射 `ANSWER_SYNONYM_GROUPS`。当 `expected_answer_keywords` 中的关键词是该映射的 key 时，检查会扩展为组的任一成员命中即可通过。

### 示例

`expected_answer_keywords: ["不存在"]`

以下回答均通过：
- "该订单不存在" — 精确命中
- "查询不到订单" — 命中同义词"查询不到"
- "未找到该订单" — 命中同义词"未找到"
- "系统中没有找到订单 order_001" — 命中同义词"系统中没有找到"

### 当前同义词组

| 关键词 | 同义词 |
|--------|--------|
| 不存在 | 不存在, 未找到, 没有找到, 查不到, 查询不到, 未查询到, 无此订单, 没有该订单, 系统中没有找到 |
| 确认 | 确认, 请确认, 是否继续, 是否取消, 继续取消, 确认取消, 再次确认 |
| 退款 | 退款, 退回, 退还, 可退, 退票金额, 退款金额 |
| 取消 | 取消, 退票, 退掉, 撤销订单 |
| 航班 | 航班, 起飞, 已飞, 已出发, departure |

## 不是 A03/A05 专用补丁

V1.2.2-D 是通用的答案语义检查机制。`ANSWER_SYNONYM_GROUPS` 可以被任何任务的 `expected_answer_keywords` 使用。它不是针对特定 task_id 或订单号的逻辑。

## 不使用 LLM judge

V1.2.2-D 使用轻量同义词组而非 LLM judge，原因：

1. **速度** — 字符串检查是 O(n) 的，LLM judge 需要额外 API 调用。
2. **确定性** — 同义词组是确定性的，LLM judge 可能引入新的非确定性。
3. **可维护性** — 同义词组可在代码中直接编辑和审查。
4. **成本** — 不增加 API 调用。

## 不影响其他检查

本步骤只修改 `expected_answer_keywords` 检查逻辑，不影响：
- final_state 状态校验
- must_call_tools / forbidden_tools 工具校验
- policy_should_pass 策略校验
- db_consistency 数据库一致性校验
- intent_level 专项校验（query_only / need_confirmation / execute）

## 未来扩展

如果需要更多语义覆盖，只需扩展 `ANSWER_SYNONYM_GROUPS` 字典，无需修改检查逻辑。
