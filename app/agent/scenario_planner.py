"""Scenario Planner — 用 LLM 将用户消息规划为结构化场景。"""

import json
import re
from app.core.llm import chat_completion

# ═══════════════════════════════════════════════════════════════════════════════
# LLM Prompt
# ═══════════════════════════════════════════════════════════════════════════════

PLANNER_SYSTEM = """你是航空公司客服场景规划器。根据用户消息和会话状态，输出结构化场景计划 JSON。

返回格式：
{
  "scenario": "seat_preference_change | refund_advice | general_query",
  "workflow": "order_flight | refund_cancel | seat",
  "intent_level": "query_only | need_confirmation | execute",
  "user_goal": "用户意图简短描述",
  "order_reference": "订单引用方式: explicit_id | demonstrative | needs_search | unknown",
  "target_seat": "目标座位号或null",
  "seat_preferences": {
    "prefer_window": true/false,
    "prefer_aisle": true/false,
    "avoid_middle": true/false,
    "require_exit_row": true/false
  },
  "subgoals": ["步骤1", "步骤2", ...],
  "required_policies": ["refund_policy", "seat_policy"] 或 [],
  "sensitive_action": "cancel_order | change_seat | none",
  "requires_confirmation": true/false,
  "missing_fields": ["order_id", "target_seat"] 或 []
}

场景判断：
- seat_preference_change: 询问座位属性、偏好靠窗/过道、换座需求
- refund_advice: 退票咨询、退款金额、取消影响
- general_query: 其他一般查询

意图级别：
- query_only: 纯查询/咨询，不要求执行操作
- need_confirmation: 表达意愿但未明确确认（我想/能不能/可以吗）
- execute: 明确执行指令（帮我/换到/确认/直接）

子目标 (subgoals) 例：
seat_preference_change 典型子目标:
  - resolve_order → get_order_info → classify_current_seat → get_seat_map
  - find_available_preferred_seats → recommend_seat → ask_confirmation_before_change

refund_advice 典型子目标:
  - resolve_order → get_order_info → get_flight_info → retrieve_refund_policy
  - calculate_refund → explain_refund_implications → ask_confirmation_before_cancel

只返回 JSON，不要其他内容。"""

# ═══════════════════════════════════════════════════════════════════════════════
# Regex fallback
# ═══════════════════════════════════════════════════════════════════════════════

def _regex_plan(message: str) -> dict:
    """当 LLM 规划失败时的规则回退。"""
    plan: dict = {
        "scenario": "general_query",
        "workflow": "order_flight",
        "intent_level": "query_only",
        "user_goal": message,
        "order_reference": "unknown",
        "target_seat": None,
        "seat_preferences": {"prefer_window": False, "prefer_aisle": False, "avoid_middle": False, "require_exit_row": False},
        "subgoals": ["resolve_order", "get_order_info"],
        "required_policies": [],
        "sensitive_action": "none",
        "requires_confirmation": False,
        "missing_fields": [],
    }

    # seat keywords
    seat_kw = ["座", "seat", "靠窗", "过道", "中间", "出口排", "换座", "换到", "窗边", "座位"]
    refund_kw = ["退款", "退票", "取消", "退", "不想要", "撤销"]
    execute_kw = ["确认取消", "确定取消", "帮我取消", "直接退", "换到", "帮我换到", "确认换", "确定换"]
    need_confirm_kw = ["想取消", "想退", "能不能取消", "可以取消", "能取消吗", "想换", "可以换", "能换吗"]

    if any(kw in message for kw in seat_kw):
        plan["scenario"] = "seat_preference_change"
        plan["workflow"] = "seat"
        plan["required_policies"] = ["seat_policy"]
        plan["subgoals"] = [
            "resolve_order", "get_order_info", "classify_current_seat",
            "get_seat_map", "find_available_preferred_seats", "recommend_seat",
            "ask_confirmation_before_change"
        ]

    if any(kw in message for kw in refund_kw):
        plan["scenario"] = "refund_advice"
        plan["workflow"] = "refund_cancel"
        plan["required_policies"] = ["refund_policy"]
        plan["subgoals"] = [
            "resolve_order", "get_order_info", "get_flight_info",
            "retrieve_refund_policy", "calculate_refund",
            "explain_refund_implications", "ask_confirmation_before_cancel"
        ]

    # intent
    if any(kw in message for kw in execute_kw):
        plan["intent_level"] = "execute"
        plan["requires_confirmation"] = False
        if plan["workflow"] == "seat":
            plan["sensitive_action"] = "change_seat"
        elif plan["workflow"] == "refund_cancel":
            plan["sensitive_action"] = "cancel_order"
    elif any(kw in message for kw in need_confirm_kw):
        plan["intent_level"] = "need_confirmation"
        plan["requires_confirmation"] = True

    # preferences
    if "靠窗" in message or "window" in message.lower():
        plan["seat_preferences"]["prefer_window"] = True
    if "过道" in message or "aisle" in message.lower():
        plan["seat_preferences"]["prefer_aisle"] = True
    if "中间" in message or "别给" in message:
        plan["seat_preferences"]["avoid_middle"] = True

    # order_reference
    if "order_" in message:
        plan["order_reference"] = "explicit_id"
    elif any(kw in message for kw in ["这", "那", "刚才"]):
        plan["order_reference"] = "demonstrative"

    # target_seat
    m = re.search(r'\b(\d{1,2}[A-F])\b', message)
    if m:
        plan["target_seat"] = m.group(1)

    # missing_fields
    plan["missing_fields"] = []
    if not plan["target_seat"] and plan["scenario"] == "seat_preference_change" and plan["intent_level"] == "execute":
        plan["missing_fields"].append("target_seat")

    return plan


# ═══════════════════════════════════════════════════════════════════════════════
# Public API
# ═══════════════════════════════════════════════════════════════════════════════

async def plan_scenario(message: str, session_state: dict | None = None) -> dict:
    """规划场景——LLM 优先，失败则 regex 回退。"""
    state = session_state or {}

    # 如果有 pending_action，直接继续上一个场景
    pending = state.get("pending_action")
    if pending and _is_confirmation(message):
        return _build_confirmation_plan(pending, state, confirmed=True)
    if pending and _is_rejection(message):
        return _build_confirmation_plan(pending, state, confirmed=False)

    try:
        response = await chat_completion(
            messages=[
                {"role": "system", "content": PLANNER_SYSTEM},
                {"role": "user", "content": f"用户消息: {message}\n会话状态: {json.dumps(state, ensure_ascii=False)}"},
            ],
            temperature=0.0,
            max_tokens=512,
        )
        plan = _parse_json(response)
        if plan and "scenario" in plan:
            return _normalize_plan(plan)
    except Exception:
        pass
    return _regex_plan(message)


def _is_confirmation(message: str) -> bool:
    """检查用户是否确认了 pending action。"""
    confirm_kw = ["确认", "好的", "行", "可以", "对", "是", "换", "取消", "退"]
    return any(kw in message for kw in confirm_kw) and not any(
        kw in message for kw in ["不确认", "不行", "别", "不要", "先不", "算了", "只是问问"]
    )


def _is_rejection(message: str) -> bool:
    """检查用户是否拒绝了 pending action。"""
    reject_kw = ["不确认", "不行", "别", "不要", "先不", "算了", "只是问问", "不用", "暂时不"]
    return any(kw in message for kw in reject_kw)


def _build_confirmation_plan(pending: dict, state: dict, confirmed: bool) -> dict:
    """根据 pending_action 和用户回复构建续接计划。"""
    action = pending.get("action", "")
    if confirmed:
        return {
            "scenario": state.get("last_scenario", "general_query"),
            "workflow": "refund_cancel" if action == "cancel_order" else "seat",
            "intent_level": "execute",
            "user_goal": f"用户确认执行 {action}",
            "order_reference": "explicit_id",
            "target_seat": pending.get("target_seat"),
            "seat_preferences": pending.get("seat_preferences", {}),
            "subgoals": [f"execute_{action}"],
            "required_policies": [],
            "sensitive_action": action,
            "requires_confirmation": False,
            "missing_fields": [],
            "_pending_confirmed": True,
            "_pending_action": pending,
        }
    else:
        return {
            "scenario": state.get("last_scenario", "general_query"),
            "workflow": "order_flight",
            "intent_level": "query_only",
            "user_goal": "用户拒绝执行操作，回到查询模式",
            "order_reference": "demonstrative",
            "target_seat": None,
            "seat_preferences": {},
            "subgoals": ["acknowledge_rejection"],
            "required_policies": [],
            "sensitive_action": "none",
            "requires_confirmation": False,
            "missing_fields": [],
            "_pending_rejected": True,
            "_pending_action": None,
        }


def _normalize_plan(plan: dict) -> dict:
    """确保所有字段都有默认值。"""
    defaults = {
        "scenario": "general_query",
        "workflow": "order_flight",
        "intent_level": "query_only",
        "user_goal": "",
        "order_reference": "unknown",
        "target_seat": None,
        "seat_preferences": {},
        "subgoals": [],
        "required_policies": [],
        "sensitive_action": "none",
        "requires_confirmation": False,
        "missing_fields": [],
    }
    for k, v in defaults.items():
        if k not in plan or plan[k] is None:
            plan[k] = v
    return plan


def _parse_json(text: str) -> dict | None:
    if not text:
        return None
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r'```(?:json)?\s*([\s\S]*?)```', text)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            pass
    m = re.search(r'\{[\s\S]*\}', text)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    return None
