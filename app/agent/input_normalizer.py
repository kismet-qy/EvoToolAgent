"""Input Normalizer — 将原始用户消息归约为结构化意图描述。

在进入场景规划/意图路由之前调用，纯规则驱动（不依赖 LLM）。
"""

import re

# ═══════════════════════════════════════════════════════════════════════════════
# 关键词字典
# ═══════════════════════════════════════════════════════════════════════════════

# 费用问句
_FEE_PATTERNS = [
    "多少钱", "费用", "收费", "价格", "补差价", "要钱吗", "收费吗",
    "付费", "额外费用", "加钱", "收费多少", "多少钱啊",
]

# 政策问句
_POLICY_PATTERNS = [
    "规则", "政策", "规定", "条款", "条件", "什么条件",
    "什么影响", "有什么影响", "后果", "取消以后", "换了以后",
    "能退吗", "能不能退", "还能退吗", "可退吗",
    "可以换吗", "能换吗", "能不能换", "可以选吗",
]

# 可能性问句（意愿表达）
_POSSIBILITY_PATTERNS = [
    "能不能", "可以吗", "可以...吗", "能...吗",
    "可不可以", "行不行", "是否可", "是不是",
    "我想看看", "看看有没有", "有什么", "有哪些",
    "有没有", "有...吗",
]

# 确认信号
_CONFIRMATION_PATTERNS = [
    "确认取消", "确定取消", "帮我取消", "直接取消", "立刻取消",
    "确认退", "确定退", "帮我退", "直接退",
    "确认换", "确定换", "帮我换", "换到", "换座到",
    "那就换", "那换", "行换", "可以换吧", "换吧",
    "好的", "行", "可以", "对", "是",
]

# 执行请求信号（显式命令式）
_EXECUTE_PATTERNS = [
    "帮我取消", "替我取消", "给我取消", "直接取消",
    "帮我退", "替我退", "帮我办理退票",
    "帮我换到", "换到", "换座到", "帮我换",
]

# 预订/改签信号（暂不支持）
_BOOKING_PATTERNS = [
    "帮我订", "订一张", "订票", "预订", "购买", "买票",
    "帮我定", "定一张", "帮我买", "我要买",
]
_REBOOKING_PATTERNS = [
    "改签", "改到", "改最近", "改航班", "改签费",
    "变更航班", "帮改", "换航班", "换个航班",
    "赶不上了", "错过了", "误机", "晚点",
]

# 座位偏好
_WINDOW_KW = ["靠窗", "窗边", "窗口", "窗户", "window", "靠窗户"]
_AISLE_KW = ["过道", "走道", "aisle", "走廊", "靠过道", "靠走道"]
_MIDDLE_AVOID_KW = ["中间", "别给我中间", "不要中间", "不想中间", "免中间", "别中间"]
_EXIT_ROW_KW = ["出口排", "紧急出口", "exit", "安全出口", "安全门"]

# 时间约束
_TIME_PATTERNS = [
    r'明天', r'后天', r'今天', r'下周', r'下个月',
    r'早上', r'上午', r'中午', r'下午', r'晚上',
    r'\d+点', r'\d+:\d+', r'\d+号', r'\d+日',
]

# 目的地约束
_DEST_PATTERNS = [
    "飞北京", "飞上海", "飞广州", "飞深圳", "飞成都",
    "去北京", "去上海", "去广州", "去深圳", "去成都",
    "飞往", "目的地",
]

# ═══════════════════════════════════════════════════════════════════════════════
# Main API
# ═══════════════════════════════════════════════════════════════════════════════

def normalize_user_input(message: str, session_state: dict | None = None) -> dict:
    """将用户消息归一化为结构化意图描述。纯规则驱动。"""
    state = session_state or {}
    msg = message
    pending_action = state.get("pending_action")

    # ── 基础字段 ──
    clean_text = msg.strip()

    # ── order_id ──
    m = re.search(r'order_[a-zA-Z0-9_]+', msg)
    explicit_order_id = m.group(0) if m else None

    # ── target_seat ──
    m = re.search(r'\b(\d{1,2}[A-F])\b', msg)
    target_seat = m.group(1) if m else None

    # ── 检测检测 ──
    is_fee_question = _match_any(msg, _FEE_PATTERNS)
    is_policy_question = _match_any(msg, _POLICY_PATTERNS)
    is_possibility_inquiry = _match_any(msg, _POSSIBILITY_PATTERNS)
    is_booking_request = _match_any(msg, _BOOKING_PATTERNS)
    is_rebooking_request = _match_any(msg, _REBOOKING_PATTERNS)

    # 确认 / 执行检测
    is_execution_request = _match_any(msg, _EXECUTE_PATTERNS) and not is_fee_question
    is_confirmation = _match_any(msg, _CONFIRMATION_PATTERNS) and (pending_action is not None)

    # 如用户说"好的/行"但没有 pending_action，不算确认
    if _match_any(msg, ["好的", "行", "可以", "对", "是"]) and not pending_action:
        is_confirmation = False

    # ── 域检测 ──
    detected_domain = _detect_domain(msg, is_booking_request, is_rebooking_request)

    # ── 动作类型 ──
    action_type = _detect_action_type(
        msg, is_fee_question, is_policy_question, is_possibility_inquiry,
        is_execution_request, is_confirmation, is_booking_request, is_rebooking_request,
        pending_action,
    )

    # ── intent_level_hint ──
    intent_level_hint = _infer_intent_level(
        action_type, is_execution_request, is_confirmation, pending_action,
    )

    # ── 座位偏好 ──
    seat_preferences = _parse_seat_preferences(msg)

    # ── 时间/目的地约束 ──
    time_constraints = _parse_time_constraints(msg)
    destination_constraints = _parse_dest_constraints(msg)

    # ── 复杂度 ──
    is_complex_multi_goal = _detect_multi_goal(msg, is_fee_question, is_policy_question)

    # ── 置信度 ──
    confidence = _estimate_confidence(msg, detected_domain, action_type)

    # ── 归一化说明 ──
    notes = _build_notes(msg, detected_domain, action_type, intent_level_hint, is_fee_question)

    return {
        "raw_text": message,
        "clean_text": clean_text,
        "detected_domain": detected_domain,
        "action_type": action_type,
        "intent_level_hint": intent_level_hint,
        "explicit_order_id": explicit_order_id,
        "target_seat": target_seat,
        "seat_preferences": seat_preferences,
        "time_constraints": time_constraints,
        "destination_constraints": destination_constraints,
        "is_confirmation": is_confirmation,
        "is_execution_request": is_execution_request,
        "is_fee_question": is_fee_question,
        "is_policy_question": is_policy_question,
        "is_complex_multi_goal": is_complex_multi_goal,
        "confidence": confidence,
        "normalization_notes": notes,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _match_any(text: str, patterns: list[str]) -> bool:
    return any(p in text for p in patterns)


def _detect_domain(msg: str, is_booking: bool, is_rebooking: bool) -> str:
    if is_booking:
        return "booking"
    if is_rebooking:
        return "rebooking"
    seat_kw = ["座位", "座", "靠窗", "过道", "中间", "出口排", "换座", "换到", "坐哪", "座位图"]
    refund_kw = ["退款", "退票", "退", "取消", "不想要"]
    flight_kw = ["航班", "飞", "起飞", "到达", "几点", "什么时候"]
    order_kw = ["订单", "票", "order"]

    if any(kw in msg for kw in seat_kw):
        return "seat"
    if any(kw in msg for kw in refund_kw):
        return "refund"
    if any(kw in msg for kw in flight_kw) and not any(kw in msg for kw in seat_kw + refund_kw):
        return "flight"
    if any(kw in msg for kw in order_kw):
        return "order"
    return "unknown"


def _detect_action_type(
    msg, is_fee, is_policy, is_possibility,
    is_exec, is_confirm, is_booking, is_rebooking, pending_action,
) -> str:
    if is_booking:
        return "unsupported"
    if is_rebooking:
        return "unsupported"
    if is_confirm and pending_action:
        return "confirmation"
    if is_exec and not is_fee:
        return "execute_request"
    if is_fee and not is_exec:
        return "fee_inquiry"
    if is_policy and not is_exec:
        return "policy_question"
    if is_possibility and not is_exec:
        return "possibility_inquiry"

    # 偏好请求
    if _match_any(msg, ["推荐", "帮我看看", "有什么", "看看有没有", "我看看"]):
        return "preference_request"
    if _match_any(msg, ["换座", "换到", "换一下", "换个"]) and not is_exec:
        return "preference_request"

    # 状态查询
    if _match_any(msg, ["在哪", "是什么", "怎么样", "状态", "查询", "查", "是哪个", "几点飞", "什么时候飞", "哪个航班"]):
        return "status_query"

    # 如果同时有费用和政策
    if is_fee and is_policy:
        return "policy_question"

    if _match_any(msg, ["取消", "退", "退款", "退票"]):
        return "possibility_inquiry"

    return "unknown"


def _infer_intent_level(action_type: str, is_exec: bool, is_confirm: bool, pending_action: dict | None) -> str:
    if is_confirm and pending_action:
        return "execute"
    if is_exec:
        return "execute"
    if action_type in ("fee_inquiry", "policy_question", "status_query", "unsupported", "unknown"):
        return "query_only"
    if action_type in ("possibility_inquiry", "preference_request"):
        return "need_confirmation"
    return "query_only"


def _parse_seat_preferences(msg: str) -> dict:
    return {
        "prefer_window": _match_any(msg, _WINDOW_KW),
        "prefer_aisle": _match_any(msg, _AISLE_KW),
        "avoid_middle": _match_any(msg, _MIDDLE_AVOID_KW),
        "require_exit_row": _match_any(msg, _EXIT_ROW_KW),
    }


def _parse_time_constraints(msg: str) -> list[str]:
    result = []
    for pat in _TIME_PATTERNS:
        m = re.search(pat, msg)
        if m:
            result.append(m.group(0))
    return result


def _parse_dest_constraints(msg: str) -> list[str]:
    result = []
    for kw in _DEST_PATTERNS:
        if kw in msg:
            result.append(kw)
    return result


def _detect_multi_goal(msg: str, is_fee: bool, is_policy: bool) -> bool:
    """检测是否为多目标复杂请求。"""
    goals = 0
    if "取消" in msg or "退" in msg:
        goals += 1
    if "影响" in msg or "后果" in msg or "规则" in msg:
        goals += 1
    if is_fee:
        goals += 1
    if is_policy:
        goals += 1
    if "换座" in msg or "靠窗" in msg or "过道" in msg:
        goals += 1
    if "推荐" in msg:
        goals += 1
    return goals >= 2


def _estimate_confidence(msg: str, domain: str, action_type: str) -> float:
    """估算归一化置信度 (0.0-1.0)。"""
    if domain == "unknown":
        return 0.5
    if action_type == "unknown":
        return 0.6
    if action_type in ("unsupported",):
        return 0.95
    if action_type in ("fee_inquiry", "policy_question", "status_query"):
        return 0.9
    if action_type in ("confirmation", "execute_request"):
        return 0.85
    return 0.75


def _build_notes(msg: str, domain: str, action_type: str, intent: str, is_fee: bool) -> list[str]:
    notes = []
    if domain == "unknown":
        notes.append("domain not confidently detected")
    if action_type == "unknown":
        notes.append("action_type not confidently detected")
    if is_fee:
        notes.append("fee question detected → must not execute sensitive tools")
    if "换座位要多少钱" in msg or "换座收费" in msg:
        notes.append("seat fee inquiry → route to knowledge_policy, forbid change_seat")
    if "能不能" in msg or "有没有" in msg:
        notes.append("possibility/preference inquiry → query_only or need_confirmation, not execute")
    return notes
