# 版本 v3.8-final-eval-suite

**日期**：2026-05-27

## 稳定能力

- 完整的 /chat Agent Runtime，6 类业务工具
- 对话状态管理器（pending_action、dialogue_focus、pending_clarification、expired_pending_action）
- 强确认 / 弱确认 / 焦点匹配确认安全机制
- 离线航班 RAG（直接 + 订单感知）
- PostgreSQL 验证模式
- Redis 会话存储（带 TTL）
- MCP stdio 服务器（5 工具，安全边界）
- 每轮 Trace 日志
- 10 层确定性评测框架

## 最终评测结果

| 评测套件 | 结果 |
|---|---|
| Smoke Eval | 17/17 |
| Dialogue State Eval | 10/10 |
| Session Context Eval | 12/12 |
| Gated RAG Chat Eval | 12/12 |
| Order-aware RAG Eval | 10/10 |
| RAG Scale Eval | meta 29/30; bm25 29/30 |
| Redis Session Eval | 5/5 |
| MCP Tools Eval | 15/15 |
| Formal Eval V3.7 | 87/87 |
| Tau-style Eval V3.8 | 任务 20/20 pass^3; 试验 60/60 |

## 快速启动

```bash
pip install -r requirements.txt
python scripts/seed_db.py --reset
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 评测命令

```bash
python scripts/run_eval_suite_summary.py
python scripts/run_smoke_eval.py
python scripts/run_dialogue_state_eval.py
python scripts/run_session_context_eval.py
python scripts/run_formal_eval.py
python scripts/run_tau_style_eval.py
```

## 已知说明

- RAG Scale 有一个预期模糊的 case（期望问题，非检索器 bug）
- Tau-style Eval 是 tau-bench 风格评测，非官方 tau-bench
- 部分口语化表达已记录为后续意图扩展工作
- Qdrant 关机警告不影响评测结果

## 可能的后续阶段

- 意图改写扩展（口语化退票/换座/升舱表达）
- 基于 LLM 的用户模拟器（Tau-style Eval）
- 官方 tau-bench 适配器
- 远程 MCP HTTP/SSE 传输
- Docker 生产配置完整验证
- 认证/权限层
