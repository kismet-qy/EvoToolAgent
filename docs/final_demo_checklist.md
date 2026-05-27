# 最终演示清单 — EvoToolAgent v3.8

## 前置条件

```bash
python scripts/seed_db.py --reset
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000 进入聊天界面。

---

## 演示流程

### 1. 通用聊天
**你好**
→ 返回问候语和功能介绍。

### 2. 订单查询
**查一下 order_001**
→ 返回 order_001 详情：航班 MU001，座位 12A，状态 active，经济舱。

### 3. 退票填槽（焦点匹配确认）
```
退票
order001
退票
```
→ 第1轮：要求提供订单号。第2轮：创建退票 pending + 显示退款金额。第3轮：执行 cancel_order（焦点匹配动作确认）。

### 4. 退票显式确认
```
退票
order001
确认
```
→ 第1轮：要求提供订单号。第2轮：创建退票 pending。第3轮：强确认执行退票。

### 5. 隐式引用退票
```
查一下 order_001
帮我把这个票退了
是的
```
→ 第1轮：查询订单。第2轮：为隐式引用的订单创建退票 pending。第3轮：弱确认执行退票。

### 6. 换座弱确认
```
帮我把 order_001 换到 14A
是的
```
→ 第1轮：创建换座 pending + 请求确认。第2轮：弱确认执行换座（focus=pending_confirmation）。

### 7. 换座 RAG 插话
```
帮我把 order_001 换到 14A
MU201 有餐食吗
是的
确认换座
```
→ 第1轮：创建换座 pending。第2轮：RAG 回答。第3轮："是的"不执行（弱确认被插话阻止）。第4轮："确认换座"执行换座。

### 8. 订单感知 RAG
```
order_001 有餐食吗
order_001 行李能带多少
```
→ 两个都解析 order_001 → flight_no → RAG 回答 + 来源引用。

### 9. 只读退票咨询
```
order_001 退票能退多少钱
```
→ 仅返回退款金额。不创建 pending_action。不执行 cancel_order。

### 10. 无待确认操作
```
确认
```
→ 返回"当前没有待确认的操作，请先告诉我要办理的业务。"

### 11. MCP 流程（通过 MCP 客户端）
```
airline_chat(session_id="mcp_demo", message="帮我把 order_001 换到 14A")
→ 返回确认提示，pending_action 存在

airline_chat(session_id="mcp_demo", message="确认")
→ 执行换座，write_action_executed=true
```

## 评测快速检查

```bash
python scripts/run_eval_suite_summary.py
```

预期：全部 10 套 PASS。
