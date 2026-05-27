# SSE Agent Event Streaming — v3.9

## 为什么加事件流

前端需要感知 Agent 运行时的关键事件（路由决策、pending 创建、工具调用、最终回答），而不是等到全部完成后才收到一个同步 JSON。事件流让前端可以在每个事件到达时更新 UI，例如显示"正在查询订单..."、"已创建待确认操作"。

## 与同步 /chat 的区别

| 维度 | POST /chat | POST /chat/stream |
|---|---|---|
| 响应 | 同步 JSON | SSE 事件流 |
| 运行时 | 同一个 Agent Runtime | 同一个 |
| 安全性 | 完全一致 | 完全一致 |
| 事件 | 仅最终结果 | start/routing/pending/tools/final/done |

## 事件格式

标准 SSE 格式：

```
event: <事件名>
data: <JSON>

```

### 事件类型

| 事件 | 触发时机 | 数据 |
|---|---|---|
| `start` | 请求开始 | session_id, message |
| `routing` | 路由决策后 | route, workflow, intent_level |
| `pending` | 创建 pending_action 后（如存在） | pending_action |
| `tools` | 工具执行后 | tools_executed, tools_blocked, write_action_executed |
| `final` | 最终回答 | answer, route, workflow, intent_level, write_action_executed, pending_action, trace_id, session_id |
| `done` | 流结束 | ok: true/false |
| `error` | 异常时 | ok: false, error, session_id |

流始终以 `done` 或 `error` 结束。

## 示例流输出

```
event: start
data: {"session_id":"demo","message":"帮我把 order_001 换到 14A"}

event: routing
data: {"route":"action_prepare","workflow":"seat","intent_level":"need_confirmation"}

event: pending
data: {"pending_action":{"action":"change_seat","order_id":"order_001","status":"waiting_confirmation",...}}

event: tools
data: {"tools_executed":[],"tools_blocked":[],"write_action_executed":false}

event: final
data: {"answer":"已找到座位14A，请确认是否换座。","route":"action_prepare","write_action_executed":false,...}

event: done
data: {"ok":true}
```

## 限制

- **事件级流，非 token 级流**：不流式输出 LLM 生成的 token。流的是 Agent 事件（路由、pending、工具、最终回答）。
- **运行时同步执行**：`handle_message` 仍然是同步调用。事件在结果返回后一次性推导发送。
- **MCP 仍为 stdio**：本任务不涉及 MCP HTTP/SSE 传输。

## 后续工作

- 真正的 token 级 LLM 流式输出
- 运行时内部钩子：tool_start / tool_result 实时事件
- 前端时间线可视化
- HTTP/SSE MCP 传输
