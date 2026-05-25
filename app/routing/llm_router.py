"""LLM Router — dry-run classification of user messages into capability routes.

Routes:
  business_tool      → order, flight, seat, refund, upgrade operations
  offline_flight_rag → meal, baggage, aircraft, delay, cabin queries
  policy_rag         → policy/rules questions without a specific order
  general_chat       → greetings, thanks, capability questions
  clarification      → ambiguous, missing required context

The router ONLY classifies. It does not call tools, RAG, or modify state.
"""

import json
import re

from app.core.llm import chat_completion
from app.routing.router_schema import RouterDecision

# ── LLM prompt ─────────────────────────────────────────────────────────────────

ROUTER_SYSTEM = """你是 EvoToolAgent 路由分类器。根据用户消息分类到唯一的 route。

Routes:
- business_tool: 需要查/改订单、航班、座位、退票、升舱等。涉及 order_id。
- offline_flight_rag: 查询航班餐食、行李规则、机型、登机口、延误政策、升舱价格。不涉及 order_id。
- policy_rag: 政策/规则咨询，不涉及具体 order_id（如"商务舱和高级经济舱有什么区别"）。
- general_chat: 打招呼、感谢、询问能力。
- clarification: 模糊指代或缺少必需上下文（如"这趟航班能带多少行李"无订单号）。

workflow:
- order: 订单查询/修改
- flight: 航班查询
- seat: 座位相关
- refund: 退票退款
- upgrade: 升舱
- rag: 离线知识检索
- policy: 政策咨询
- chat: 闲聊
- unknown: 无法判断

只输出 JSON，不要其他内容。格式:
{
  "route": "business_tool",
  "workflow": "order",
  "confidence": 0.85,
  "reason": "用户要求查询 order_001",
  "is_write_action": false,
  "requires_confirmation": false,
  "target_order_id": "order_001",
  "target_flight_no": null,
  "target_cabin": null,
  "target_seat": null,
  "missing_fields": []
}

置信度规则:
- 0.9+: 明确的 order_id、flight_no 或关键词
- 0.7-0.9: 有上下文但不够明确
- <0.7: 模糊指代

write_action 判断:
- "换到"、"取消"、"升到"、"升舱"（执行型）→ is_write_action=true
- "查"、"看一下"、"多少钱"（查询型）→ 不标记 write

requires_confirmation:
- is_write_action=true → requires_confirmation=true
- 涉及状态修改必须确认

missing_fields:
- 缺少 order_id 时填 ["order_id"]
- 缺少 flight_no 且无订单上下文时填 ["flight_no_or_order_id"]
- 缺少 seat 时填 ["target_seat"]"""


# ── Regex fallback ─────────────────────────────────────────────────────────────

def _regex_routing(message: str, session: dict | None = None) -> RouterDecision:
    """Deterministic fallback routing when LLM is unavailable."""
    msg = message
    s = session or {}

    # Extract entities
    order_match = re.search(r'order_\w+', msg, re.IGNORECASE)
    flight_match = re.search(r'(?:MU|CZ|CA|HU|FM|ZH|HO|3U|GS|MF|SC)\d{3,4}', msg, re.IGNORECASE)
    seat_match = re.search(r'(\d{1,2}[A-Fa-f])', msg)
    cabin_match = re.search(r'(商务舱|高级经济舱|经济舱|business|premium_economy|economy)', msg)

    order_id = order_match.group(0).lower() if order_match else None
    flight_no = flight_match.group(0).upper() if flight_match else None
    target_seat = seat_match.group(1).upper() if seat_match else None
    target_cabin = cabin_match.group(1) if cabin_match else None

    # ── RAG keywords ──
    rag_only_kw = ["餐食", "有餐食", "吃", "meal", "行李能带", "baggage",
                   "是什么机型", "aircraft", "机型", "几点起飞", "几点到达",
                   "延误了怎么办", "delay", "登机口", "gate"]
    rag_or_policy_kw = ["有什么区别", "哪个更好", "什么舱位好"]
    policy_kw = ["退票规则", "改签规则", "能不能退", "可以退吗"]

    has_rag_only = any(kw in msg for kw in rag_only_kw)
    has_rag_policy = any(kw in msg for kw in rag_or_policy_kw)
    has_policy = any(kw in msg for kw in policy_kw)

    # ── Business keywords ──
    write_kw = ["帮我换", "换到", "换座", "帮我取消", "取消订单", "退票", "退掉",
                "帮我升", "升到", "升舱", "帮我退", "把票退", "把票取消",
                "我要退票", "我要取消"]
    query_kw = ["查", "看一下", "看看", "多少钱", "能退多少", "状态", "信息"]

    is_write = any(kw in msg for kw in write_kw)
    # Query-only override: "多少钱"/"多少" with refund context → not a write
    if is_write and any(kw in msg for kw in ["多少钱", "能退多少", "扣多少", "多少", "费用"]):
        if any(kw in msg for kw in ["退票", "退", "退款", "取消"]):
            if not any(kw in msg for kw in ["帮我退", "帮我取消", "我要退", "我要取消", "把票退", "把票取消", "退掉"]):
                is_write = False
    is_query = any(kw in msg for kw in query_kw)

    # ── Chat keywords ──
    chat_kw = ["你好", "您好", "嗨", "hello", "谢谢", "多谢", "再见", "拜拜",
               "你能做什么", "介绍一下", "你是谁"]

    if any(kw in msg for kw in chat_kw) and not order_id and not flight_no:
        return RouterDecision(route="general_chat", workflow="chat",
                            confidence=0.95, reason="greeting or chat keyword detected")

    # ── Route decision ──
    if order_id:
        if is_write:
            if "换" in msg or "座" in msg:
                return RouterDecision(route="business_tool", workflow="seat",
                    confidence=0.85, reason=f"write action on {order_id}",
                    is_write_action=True, requires_confirmation=True,
                    target_order_id=order_id, target_seat=target_seat)
            if "升" in msg or "舱" in msg:
                return RouterDecision(route="business_tool", workflow="upgrade",
                    confidence=0.85, reason=f"upgrade on {order_id}",
                    is_write_action=True, requires_confirmation=True,
                    target_order_id=order_id, target_cabin=target_cabin)
            if "取消" in msg or "退" in msg:
                return RouterDecision(route="business_tool", workflow="refund",
                    confidence=0.85, reason=f"cancel/refund on {order_id}",
                    is_write_action=True, requires_confirmation=True,
                    target_order_id=order_id)
        if "航班" in msg or "flight" in msg.lower():
            return RouterDecision(route="business_tool", workflow="flight",
                confidence=0.85, reason=f"flight query for {order_id}",
                target_order_id=order_id)
        if "退款" in msg or "退票" in msg or "退" in msg:
            return RouterDecision(route="business_tool", workflow="refund",
                confidence=0.85, reason=f"refund inquiry for {order_id}",
                target_order_id=order_id, is_write_action=is_write,
                requires_confirmation=is_write, missing_fields=[])
        return RouterDecision(route="business_tool", workflow="order",
            confidence=0.9, reason=f"order query {order_id}",
            target_order_id=order_id)

    if flight_no:
        # Flight_no without order_id → RAG
        return RouterDecision(route="offline_flight_rag", workflow="rag",
            confidence=0.9, reason=f"flight_no {flight_no} without order_id → RAG",
            target_flight_no=flight_no)

    if has_rag_only:
        return RouterDecision(route="offline_flight_rag", workflow="rag",
            confidence=0.8, reason="RAG keyword detected")

    if has_rag_policy:
        return RouterDecision(route="policy_rag", workflow="policy",
            confidence=0.75, reason="policy/comparison keyword detected")

    if has_policy and not order_id:
        return RouterDecision(route="policy_rag", workflow="policy",
            confidence=0.8, reason="policy keyword detected")

    # ── Ambiguous ──
    # ── Write intent without order_id → clarification ──
    if is_write and not order_id and not flight_no:
        return RouterDecision(route="clarification", workflow="unknown",
            confidence=0.6, reason="write intent without order_id or flight context",
            is_write_action=False, requires_confirmation=False,
            missing_fields=["order_id"])

    # ── Ambiguous ──
    if any(kw in msg for kw in ["这趟", "这个航班", "我这趟", "我那趟",
                                "这张票", "我那票", "刚才那个", "它"]):
        return RouterDecision(route="clarification", workflow="unknown",
            confidence=0.5, reason="demonstrative reference without context",
            missing_fields=["flight_no_or_order_id"])

    # Fallback
    return RouterDecision(route="general_chat", workflow="chat",
                        confidence=0.6, reason="no clear signal → general_chat")


# ── Postprocessing ──────────────────────────────────────────────────────────────

def _postprocess_decision(d: RouterDecision, message: str, session: dict) -> RouterDecision:
    """Normalize router output with deterministic business rules."""

    # A. Route=offline_flight_rag → workflow must be "rag"
    if d.route == "offline_flight_rag":
        d.workflow = "rag"

    # B. flight_no uppercase normalization
    if d.target_flight_no:
        d.target_flight_no = d.target_flight_no.upper()

    # C. Demonstrative + RAG keywords without explicit context → clarification
    demonstrative_kw = ["这趟航班", "这个航班", "该航班", "这趟", "这个航班",
                        "那个航班", "这趟飞机", "这个飞机"]
    # Single-syllable pronouns (它, 其, 这, 那) only trigger when paired with topic
    pronoun_kw = ["它", "其"]
    rag_topics = ["行李", "餐食", "机型", "登机口", "航站楼", "延误", "升舱",
                  "退票规则", "baggage", "meal", "aircraft", "gate", "terminal", "delay",
                  "几点", "起飞", "到达"]
    has_demo = any(kw in message for kw in demonstrative_kw)
    has_pronoun = any(kw in message for kw in pronoun_kw)
    has_rag_topic = any(kw in message for kw in rag_topics)
    has_explicit_context = bool(d.target_flight_no or d.target_order_id
                                or session.get("last_order_id")
                                or session.get("active_order_id")
                                or session.get("flight_no")
                                or session.get("last_flight_no"))
    if (has_demo or has_pronoun) and has_rag_topic and not has_explicit_context:
        d.route = "clarification"
        d.workflow = "unknown"
        d.is_write_action = False
        d.requires_confirmation = False
        missing = d.missing_fields or []
        if "flight_no_or_order_id" not in missing:
            missing.append("flight_no_or_order_id")
        d.missing_fields = missing
        d.reason = "demonstrative reference without flight_no or order_id context"
        d.confidence = 0.6

    # D. order_id + flight keywords → workflow=flight (not write)
    flight_kw = ["航班", "起飞", "到达", "延误", "登机口", "航站楼",
                 "flight", "departure", "arrival", "delay", "gate", "terminal"]
    if d.target_order_id and any(kw in message for kw in flight_kw) and not d.is_write_action:
        if d.workflow not in ("seat", "refund", "upgrade"):
            d.workflow = "flight"

    # E. Policy "why" questions → policy_rag
    policy_why_kw = ["为什么退票要先确认", "为什么换座不能直接执行",
                     "确认之前系统应该做什么", "为什么需要确认"]
    if any(kw in message for kw in policy_why_kw):
        if not d.target_order_id and not d.is_write_action:
            d.route = "policy_rag"
            d.workflow = "policy"
            d.reason = "policy/rule explanation question"

    # F. Pure confirmation without pending → clarification
    pure_confirm = ["确认", "确定"]
    msg_stripped = message.strip().rstrip("。！？.!?…~ ")
    if msg_stripped in pure_confirm or (len(msg_stripped) <= 4 and any(kw in msg_stripped for kw in pure_confirm)):
        has_pending = bool(session.get("pending_action"))
        if not has_pending and not d.target_order_id and not d.is_write_action:
            d.route = "clarification"
            d.workflow = "unknown"
            d.requires_confirmation = False
            missing = d.missing_fields or []
            if "pending_action" not in missing:
                missing.append("pending_action")
            d.missing_fields = missing
            d.reason = "confirmation without pending_action"

    # G. order_id present → always business_tool, and infer workflow from msg
    if d.target_order_id:
        if d.route != "business_tool":
            d.route = "business_tool"
        # Also correct workflow when it's order but msg is flight/RAG-like
        flight_kw_all = ["航班", "起飞", "到达", "延误", "登机口", "航站楼",
                         "flight", "departure", "arrival", "delay", "gate",
                         "terminal", "在哪", "到哪", "从哪", "位置", "哪里",
                         "餐食", "行李", "几点", "机型"]
        seat_kw_all = ["座位", "换座", "换到", "靠窗", "过道", "seat"]
        refund_kw_all = ["退款", "退票", "退", "取消", "refund", "cancel"]
        upgrade_kw_all = ["升舱", "升级", "upgrade"]
        if any(kw in message for kw in flight_kw_all):
            d.workflow = "flight"
        elif any(kw in message for kw in seat_kw_all):
            d.workflow = "seat"
        elif any(kw in message for kw in refund_kw_all):
            d.workflow = "refund"
        elif any(kw in message for kw in upgrade_kw_all):
            d.workflow = "upgrade"
        # else keep existing workflow
        d.reason = f"order_id {d.target_order_id} present → business_tool"

    # H. Pure confirmation WITH pending → route based on pending action
    if msg_stripped in pure_confirm:
        has_pending = bool(session.get("pending_action"))
        if has_pending:
            pa = session.get("pending_action", {})
            pa_action = pa.get("action", pa.get("action_name", ""))
            d.route = "business_tool"
            d.requires_confirmation = False
            d.is_write_action = True
            d.target_order_id = pa.get("order_id", d.target_order_id)
            d.target_seat = pa.get("target_seat", d.target_seat)
            d.target_cabin = pa.get("target_cabin", d.target_cabin)
            if pa_action == "change_seat":
                d.workflow = "seat"
            elif pa_action in ("cancel_order",):
                d.workflow = "refund"
            elif pa_action == "execute_upgrade":
                d.workflow = "upgrade"
            else:
                d.workflow = "order"
            d.reason = f"confirmation of pending {pa_action}"
            d.missing_fields = []

    return d


# ── Public API ─────────────────────────────────────────────────────────────────

async def route_message_dry_run(
    message: str,
    session_summary: dict | None = None,
    normalized_input: dict | None = None,
) -> RouterDecision:
    """Classify a user message into a route. Fast-rule first, LLM second, regex fallback.

    Does NOT execute any tools. Does NOT call RAG. Does NOT modify state.
    """
    import time as _time
    session = session_summary or {}
    t0 = _time.perf_counter()

    # ── Step 1: Fast rule routing ──
    try:
        from app.routing.fast_shadow_router import fast_route_message
        fast_decision = fast_route_message(message, session, normalized_input)
        if fast_decision is not None:
            fast_decision.latency_ms = (_time.perf_counter() - t0) * 1000
            return _postprocess_decision(fast_decision, message, session)
    except Exception:
        pass

    # ── Step 2: LLM routing ──
    try:
        ctx = json.dumps({
            "session": session,
            "normalized": normalized_input or {},
        }, ensure_ascii=False)

        response = await chat_completion(
            messages=[
                {"role": "system", "content": ROUTER_SYSTEM},
                {"role": "user", "content": f"上下文: {ctx}\n用户消息: {message}"},
            ],
            temperature=0.0,
            max_tokens=256,
        )
        parsed = _parse_llm_json(response)
        if parsed and "route" in parsed:
            d = _build_decision(parsed)
            d.router_backend = "llm"
            d.latency_ms = (_time.perf_counter() - t0) * 1000
            return _postprocess_decision(d, message, session)
    except Exception:
        pass

    # ── Step 3: Regex fallback ──
    d = _regex_routing(message, session)
    d.router_backend = "regex_fallback"
    d.latency_ms = (_time.perf_counter() - t0) * 1000
    return _postprocess_decision(d, message, session)


# ── JSON parser ────────────────────────────────────────────────────────────────

def _parse_llm_json(text: str) -> dict | None:
    if not text:
        return None
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r'\{[\s\S]*\}', text)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    return None


def _build_decision(parsed: dict) -> RouterDecision:
    return RouterDecision(
        route=parsed.get("route", "general_chat"),
        workflow=parsed.get("workflow", "unknown"),
        confidence=float(parsed.get("confidence", 0.5)),
        reason=parsed.get("reason", ""),
        is_write_action=bool(parsed.get("is_write_action", False)),
        requires_confirmation=bool(parsed.get("requires_confirmation", False)),
        target_order_id=parsed.get("target_order_id"),
        target_flight_no=parsed.get("target_flight_no"),
        target_cabin=parsed.get("target_cabin"),
        target_seat=parsed.get("target_seat"),
        missing_fields=parsed.get("missing_fields", []) or [],
    )
