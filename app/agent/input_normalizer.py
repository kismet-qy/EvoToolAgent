"""Input Normalizer — 将原始用户消息归约为结构化意图描述。

V2.0.3: 支持 memory_context 用于 followup 检测和隐式引用。
"""

import re

# ═══════════════════════════════════════════════════════════════════════════════
# 关键词字典
# ═══════════════════════════════════════════════════════════════════════════════

_FEE_PATTERNS = [
    "多少钱", "费用", "收费", "价格", "补差价", "要钱吗", "收费吗",
    "付费", "额外费用", "加钱", "收费多少", "多少钱啊", "花钱吗",
    "费用呢", "花钱", "要钱",
]
_POLICY_PATTERNS = [
    "规则", "政策", "规定", "条款", "条件", "什么条件",
    "什么影响", "有什么影响", "后果", "取消以后", "换了以后",
    "能退吗", "能不能退", "还能退吗", "可退吗",
    "可以换吗", "能换吗", "能不能换", "可以选吗",
]
_POSSIBILITY_PATTERNS = [
    "能不能", "可以吗", "可不可以", "行不行", "是否可", "是不是",
    "我想看看", "看看有没有", "有什么", "有哪些", "有没有",
]
_CONFIRMATION_PATTERNS = [
    "确认取消", "确定取消", "帮我取消", "直接取消", "立刻取消",
    "确认退", "确定退", "帮我退", "直接退",
    "确认换", "确定换", "帮我换", "换到", "换座到",
    "那就换", "那换", "行换", "可以换吧", "换吧",
    "好的", "行", "可以", "对", "是",
    "就这个", "就换这个", "就是这个", "就它",
    "那就换你推荐的", "那就推荐的那个", "换你推荐的",
    "确认", "确定",
]
_EXECUTE_PATTERNS = [
    "帮我取消", "替我取消", "给我取消", "直接取消",
    "帮我退", "替我退", "帮我办理退票",
    "帮我把票退了", "把票退了", "把票退了吧",
    "帮我把票取消", "我要退票", "我要取消",
    "帮我换到", "换到", "换座到", "帮我换",
    "换座", "换座位", "我要换", "换一下",
    "换个", "改座", "改成",
    # V2.3: upgrade execution patterns
    "帮我升到", "我要升到", "帮我升级到", "我要升级到",
    "升到", "升级到",
]
_UPGRADE_EXECUTE_PREFIX = ["帮我", "我要", "给我", "替我把"]
_BOOKING_PATTERNS = [
    "帮我订", "订一张", "订票", "预订", "购买", "买票",
    "帮我定", "定一张", "帮我买", "我要买",
]
_REBOOKING_PATTERNS = [
    "改签", "改到", "改最近", "改航班", "改签费",
    "变更航班", "帮改", "换航班", "换个航班",
    "赶不上了", "错过了", "误机", "晚点",
]
_WINDOW_KW = ["靠窗", "窗边", "窗口", "窗户", "window", "靠窗户"]
_AISLE_KW = ["过道", "走道", "aisle", "走廊", "靠过道", "靠走道"]
_MIDDLE_AVOID_KW = ["中间", "别给我中间", "不要中间", "不想中间", "免中间", "别中间"]
_EXIT_ROW_KW = ["出口排", "紧急出口", "exit", "安全出口", "安全门"]
_SEAT_KW = ["座位", "座", "坐", "座席", "seat", "换座", "改座", "换到"]
_TIME_PATTERNS = [
    r'明天', r'后天', r'今天', r'下周', r'下个月',
    r'早上', r'上午', r'中午', r'下午', r'晚上',
    r'\d+点', r'\d+:\d+', r'\d+号', r'\d+日',
]
_DEST_PATTERNS = [
    "飞北京", "飞上海", "飞广州", "飞深圳", "飞成都",
    "去北京", "去上海", "去广州", "去深圳", "去成都",
    "飞往", "目的地",
]
_IMPLICIT_ORDER_KW = ["我的航班", "我的票", "我的订单", "我那张票", "我这票",
                      "这张票", "那趟航班", "刚才那个", "之前那个", "上个",
                      "我这个", "我那"]
_FOLLOWUP_KW = ["那", "那就", "那你", "那这样", "这么说", "推荐", "给我推荐",
                "推荐一个", "给我推荐个", "换好一点的", "好一点的"]
_UPGRADE_KW = ["升舱", "升级舱位", "升等", "升级", "upgrade",
               "升商务舱", "升到商务", "升成商务", "升到", "升成"]

# V2.3: cabin class synonyms → canonical name
_CABIN_SYNONYMS: dict[str, str] = {
    "高级经济舱": "premium_economy",
    "超级经济舱": "premium_economy",
    "优选经济舱": "premium_economy",
    "premium economy": "premium_economy",
    "premium_economy": "premium_economy",
    "商务舱": "business",
    "business": "business",
    "经济舱": "economy",
    "economy": "economy",
}

# ═══════════════════════════════════════════════════════════════════════════════
# Main API
# ═══════════════════════════════════════════════════════════════════════════════

def normalize_user_input(
    message: str,
    session_state: dict | None = None,
    memory_context: dict | None = None,
) -> dict:
    """将用户消息归一化为结构化意图描述。"""
    state = session_state or {}
    mem = memory_context or {}
    msg = message
    pending_action = state.get("pending_action")

    clean_text = msg.strip()

    # ── V2.1: smalltalk detection（必须在业务关键词检测之前）──
    _SMALLTALK_KW = ["你好", "您好", "嗨", "hello", "hi", "你是谁", "介绍一下你自己",
                     "你能做什么", "你会什么", "谢谢", "多谢", "感谢", "再见", "拜拜",
                     "早上好", "晚上好", "晚安", "在吗", "在不在"]
    _BUSINESS_KW = ["order", "订单", "航班", "座位", "换座", "改座", "退票", "取消",
                    "退款", "升舱", "flight", "seat", "refund", "cancel", "upgrade",
                    "改签", "换到", "座", "票", "飞"]
    is_smalltalk = _match_any(msg, _SMALLTALK_KW) and not _match_any(msg, _BUSINESS_KW)

    # ── order_id: 显式 + 变形归一化 ──
    explicit_order_id = None
    normalized_order_id = None
    # 标准格式
    m = re.search(r'order_[a-zA-Z0-9_]+', msg)
    if m:
        explicit_order_id = m.group(0)
        normalized_order_id = explicit_order_id
    # 变形: order001, order 001, order-001, ORDER001
    m = re.search(r'order[\s\-]*(\w+)', msg, re.IGNORECASE)
    if m and not normalized_order_id:
        suffix = m.group(1).lower()
        normalized_order_id = f"order_{suffix}"
        explicit_order_id = m.group(0)

    # ── V2.1: order context switch detection（必须在 seat-change 检测之前）──
    is_order_context_switch = False
    if explicit_order_id:
        _ORDER_SWITCH_KW = ["切换", "切到", "改查", "再查", "现在看"]
        if _match_any(msg, _ORDER_SWITCH_KW):
            is_order_context_switch = True
        elif ("换成" in msg or "换到" in msg) and not (
            re.search(r'(?:^|[^A-Za-z0-9])\d{1,2}\s*[A-Fa-f](?:[^A-Za-z0-9]|$)', msg)):
            if _match_any(msg, ["查", "看", "问", "退", "航班", "信息", "详情", "状态"]):
                is_order_context_switch = True

    # ── target_seat (V2.0.4: 精确提取 + 模糊检测) ──
    target_seat = None
    ambiguous_seat_reference = False
    seat_change_requested = False
    seat_fee_inquiry = False

    # 精确: 数字 + 大写字母 (11A, 12C, 14F)，支持小写、空格、中文相邻
    # 不能用 \b — Python 3 Unicode 模式把中文当 word char，\b 在"换12C"之间不匹配
    m = re.search(r'(?:^|[^A-Za-z0-9])(\d{1,2})\s*([A-Fa-f])(?:[^A-Za-z0-9]|$)', msg)
    if m:
        target_seat = f"{m.group(1)}{m.group(2).upper()}"
        if not is_order_context_switch:
            seat_change_requested = "换" in msg or any(kw in msg for kw in ["换到", "换座到", "换去", "改成"] + _EXECUTE_PATTERNS)

    # 模糊: 只有数字没有字母 ("换12", "换12吧", "12")
    if not target_seat and not is_order_context_switch:
        m = re.search(r'换\s*(\d{1,2})\b', msg)
        if m:
            ambiguous_seat_reference = True
            seat_change_requested = True

    # 换座请求检测（无具体座位号）
    if not seat_change_requested and not is_order_context_switch:
        seat_change_requested = _match_any(msg, ["换座", "帮我换", "我要换", "换个座位", "换个位置"])

    # ── target_cabin (V2.3: cabin class extraction for upgrade) ──
    target_cabin = None
    _msg_lower = msg.lower()
    for _synonym, _canonical in _CABIN_SYNONYMS.items():
        if _synonym in msg or _synonym in _msg_lower:
            target_cabin = _canonical
            break

    # ── 检测 ──
    is_fee_question = _match_any(msg, _FEE_PATTERNS)

    # ── upgrade execution detection (V2.3) ──
    is_upgrade_execution = False
    if _match_any(msg, _UPGRADE_KW) and not is_fee_question:
        # "帮我升到商务舱" → execution; "升舱多少钱" → fee inquiry
        has_exec_prefix = any(msg.startswith(p) or p in msg for p in _UPGRADE_EXECUTE_PREFIX)
        if has_exec_prefix or target_cabin:
            is_upgrade_execution = True

    # 换座费用问询（依赖 is_fee_question）
    seat_fee_inquiry = is_fee_question and _match_any(msg, _SEAT_KW + ["换座", "换到", "换座位"])
    is_policy_question = _match_any(msg, _POLICY_PATTERNS)
    is_possibility_inquiry = _match_any(msg, _POSSIBILITY_PATTERNS)
    is_booking_request = _match_any(msg, _BOOKING_PATTERNS)
    is_rebooking_request = _match_any(msg, _REBOOKING_PATTERNS)
    # 否定/拒绝检测
    _NEGATION_KW = [
        "不换", "别换", "不要换", "不想换", "不用换",
        "不取消", "别取消", "不要取消",
        "不退", "别退", "不要退", "不想退",
        "不退了", "别退了", "不退票", "不退款",
        "算了", "先不", "不用了", "不需要", "不退了",
        "否", "不", "别", "不要", "没", "无", "没有", "不是", "不对", "没事",
        "no", "No", "NO",
    ]
    # 只要消息整体表达的就是拒绝语义
    _is_rejection = _match_any(msg, _NEGATION_KW) or (
        msg.strip().startswith("不") and len(msg.strip()) <= 6 and seat_change_requested
    )

    # V2.1: execution_forbidden — 明确声明只是咨询，不是要执行
    _EXECUTION_FORBIDDEN_KW = [
        "不是要取消", "不要取消", "别取消", "先别取消",
        "先别操作", "不要操作", "只是问问", "只想知道",
        "先看看", "先查一下", "只是查询", "只是查",
        "don't cancel", "do not cancel", "just checking",
        "我不是要", "我不是想", "我不要", "不执行", "别执行",
    ]
    execution_forbidden = _is_rejection or _match_any(msg, _EXECUTION_FORBIDDEN_KW)

    # 执行请求：匹配执行模式 OR (有目标座位号 + 消息含"换")，排除否定句
    # order_context_switch 不是执行请求，execution_forbidden 也不是
    is_execution_request = (
        (not _is_rejection) and (not is_order_context_switch) and
        (not execution_forbidden) and
        (_match_any(msg, _EXECUTE_PATTERNS) or (target_seat is not None and "换" in msg) or is_upgrade_execution)
        and not is_fee_question)
    is_confirmation = _match_any(msg, _CONFIRMATION_PATTERNS) and (pending_action is not None)

    if _match_any(msg, ["好的", "行", "可以", "对", "是"]) and not pending_action:
        is_confirmation = False

    # ── V2.0.3.3.1: 纯确认检测（严格）──
    is_pure_confirmation, confirmation_reason = _detect_pure_confirmation(msg, pending_action)

    # ── 隐式引用 & 后续检测 (V2.0.3) ──
    is_followup = _detect_followup(msg, mem)
    implicit_reference_type = _detect_implicit_reference(msg, mem)

    # ── 域检测 (增强: 跟踪问题从 memory 继承 domain) ──
    detected_domain = _detect_domain_enhanced(msg, is_booking_request, is_rebooking_request, is_followup, mem)
    if is_smalltalk:
        detected_domain = "smalltalk"
    elif is_order_context_switch:
        detected_domain = "order"

    # ── 动作类型 ──
    if is_smalltalk:
        action_type = "smalltalk"
    elif is_order_context_switch:
        action_type = "order_context_switch"
    else:
        action_type = _detect_action_type(
            msg, is_fee_question, is_policy_question, is_possibility_inquiry,
            is_execution_request, is_confirmation, is_booking_request, is_rebooking_request,
            pending_action, is_followup, mem,
        )

    # ── intent_level_hint ──
    intent_level_hint = _infer_intent_level(action_type, is_execution_request, is_confirmation, pending_action)

    # ── 能力需求检测 ──
    capability_required, capability_supported = _detect_capability(msg, is_fee_question)

    # ── 座位偏好 ──
    seat_preferences = _parse_seat_preferences(msg)

    # ── 约束 ──
    time_constraints = _parse_time_constraints(msg)
    destination_constraints = _parse_dest_constraints(msg)
    is_complex_multi_goal = _detect_multi_goal(msg, is_fee_question, is_policy_question)
    confidence = _estimate_confidence(msg, detected_domain, action_type, is_followup, mem)
    notes = _build_notes(msg, detected_domain, action_type, intent_level_hint, is_fee_question, is_followup, mem)

    return {
        "raw_text": message,
        "clean_text": clean_text,
        "detected_domain": detected_domain,
        "action_type": action_type,
        "intent_level_hint": intent_level_hint,
        "explicit_order_id": explicit_order_id,
        "normalized_order_id": normalized_order_id,
        "target_seat": target_seat,
        "ambiguous_seat_reference": ambiguous_seat_reference,
        "seat_change_requested": seat_change_requested,
        "seat_fee_inquiry": seat_fee_inquiry,
        "seat_preferences": seat_preferences,
        "time_constraints": time_constraints,
        "destination_constraints": destination_constraints,
        "is_confirmation": is_confirmation,
        "is_execution_request": is_execution_request,
        "is_order_context_switch": is_order_context_switch,
        "switch_target_order_id": normalized_order_id if is_order_context_switch else None,
        "is_smalltalk": is_smalltalk,
        "execution_forbidden": execution_forbidden,
        "is_fee_question": is_fee_question,
        "is_policy_question": is_policy_question,
        "is_complex_multi_goal": is_complex_multi_goal,
        "is_followup": is_followup,
        "implicit_reference_type": implicit_reference_type,
        "capability_required": capability_required,
        "capability_supported": capability_supported,
        "confidence": confidence,
        "normalization_notes": notes,
        # V2.0.3.3.1
        "is_pure_confirmation": is_pure_confirmation,
        "confirmation_reason": confirmation_reason,
        # V2.3: upgrade
        "target_cabin": target_cabin,
        "is_upgrade_execution": is_upgrade_execution,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Followup & implicit reference (V2.0.3)
# ═══════════════════════════════════════════════════════════════════════════════

# 纯确认关键词（仅多字确认词或明确的确认短语，不含 "是"/"对"/"行"/"可以" 等单字）
_PURE_CONFIRM_KW = [
    "确认", "确定", "好的",
    "就这个", "就换这个", "就是这个", "就它",
    "换吧", "可以换吧", "那就换", "那换",
    "确认取消", "确定取消", "确认退", "确定退",
    "确认换到", "确定换到", "嗯",
]

# 单字确认词（仅当整条消息就是这一个字时才算确认）
_SINGLE_CHAR_CONFIRM = {"可以", "行", "对", "是", "好"}

# 弱确认词（用于纯确认检测中的短消息匹配）
_WEAK_CONFIRM = ["是的", "对", "嗯", "没错", "可以", "好的", "是", "好", "行"]

# 排除词：包含以下词的肯定不是纯确认
_NOT_PURE_CONFIRM_KW = [
    "哪飞到哪", "从哪到哪", "从哪飞", "飞到哪", "飞哪",
    "我的票", "我的航班", "我的订单", "我那张", "我这票",
    "订单", "航班", "座位", "靠窗", "过道", "中间",
    "花钱吗", "多少钱", "收费吗", "费用",
    "能不能", "有没有", "有什么", "可以换吗",
    "退多少钱", "取消有什么影响", "有什么影响",
    "推荐", "order", "状态",
]


def _detect_pure_confirmation(msg: str, pending_action: dict | None) -> tuple[bool, str]:
    """严格检测是否为纯确认消息。

    纯确认条件:
    1. 短消息（≤12 中文字符 或 ≤20 总字符）
    2. 不包含任何业务查询关键词
    3. 包含确认关键词，或整条消息就是一个确认单字
    """
    stripped = msg.strip().rstrip("。！？.!?…~ 　")
    cn_chars = sum(1 for c in stripped if '一' <= c <= '鿿')
    total_len = len(stripped)

    # 长度检查
    if cn_chars > 12 and total_len > 20:
        return False, f"消息过长（{cn_chars}个中文字，{total_len}总字符），不是纯确认"

    # 多字确认：先于排除检查，避免"推荐"等词误杀"换你推荐的那个"
    for kw in _PURE_CONFIRM_KW:
        if kw in msg:
            if pending_action:
                return True, f"确认词'{kw}' + pending_action存在 → 纯确认"
            else:
                return True, f"确认词'{kw}'，无pending_action → 纯确认（router转为clarification）"

    # 排除检查：包含业务查询词
    for kw in _NOT_PURE_CONFIRM_KW:
        if kw in msg:
            return False, f"消息包含业务查询词 '{kw}'，不是纯确认"

    # 单字确认：整条消息（去标点）就是一个确认字
    if stripped in _SINGLE_CHAR_CONFIRM:
        if pending_action:
            return True, f"单字确认'{stripped}' + pending_action存在 → 纯确认"
        else:
            return False, f"单字确认'{stripped}'但无pending_action → 不视为纯确认（由router处理）"

    # 否定/无关单字/短词 → 绝对不视为确认
    _NEGATION_SINGLE = {"否", "不", "别", "没", "无", "不要", "没有", "不是", "不对",
                        "no", "n", "N", "No", "NO", "non", "Non",
                        "别吧", "不换", "不退", "不取消", "不要了", "不换了", "没事", "没了"}
    if stripped in _NEGATION_SINGLE or stripped.rstrip("。！？.!?…~ 　") in _NEGATION_SINGLE:
        return False, f"否定/无关词'{stripped}' → 不是确认"

    # V3.10: 问候/社交短词 → 绝对不视为确认（即使 pending_action 存在）
    _GREETING_SOCIAL = {
        "你好", "您好", "hello", "hi", "早上好", "下午好", "晚上好",
        "你好啊", "在吗", "在不在", "谢谢", "谢谢你", "辛苦了",
        "算了", "不用了", "晚安", "再见", "拜拜", "嗯嗯", "哦",
    }
    if stripped.lower() in _GREETING_SOCIAL:
        return False, f"问候/社交词'{stripped}' → 不是确认"

    # V3.10: 短消息 + pending_action → 仅在消息含确认词/动作词时视为确认
    # 不再把任意短消息当作疑似确认。保留焦点匹配动作词（退票/换座/升舱等）
    _FOCUS_ACTION_KW = {"退票", "取消", "换座", "升舱", "退款",
                        "取消订单", "退", "换", "升",
                        "退吧", "换吧", "升吧", "可以退", "可以换", "可以升",
                        "那就退", "那就换", "那就升", "办理退票", "办理取消", "办理升舱"}
    if pending_action and total_len <= 8 and cn_chars <= 5:
        if stripped in _SINGLE_CHAR_CONFIRM:
            return True, f"单字确认'{stripped}' + pending_action存在 → 纯确认"
        for kw in _WEAK_CONFIRM:
            if kw in stripped:
                return True, f"弱确认词'{kw}' + pending_action存在 → 纯确认"
        if stripped in _FOCUS_ACTION_KW:
            return True, f"焦点匹配动作词'{stripped}' + pending_action存在 → 纯确认"
        return False, f"短消息'{stripped}'不含确认词 → 不是确认"

    return False, "消息不包含确认关键词"


def _get_topic_from_context(mem: dict) -> str | None:
    """从 merged context 获取当前话题（session > mem0）。"""
    return mem.get("session_last_topic") or mem.get("recent_topic")


def _get_workflow_from_context(mem: dict) -> str | None:
    return mem.get("session_last_workflow") or mem.get("recent_workflow")


def _detect_followup(msg: str, mem: dict) -> bool:
    """检测是否为后续追问（依赖前文语境）。"""
    if _match_any(msg, _FOLLOWUP_KW):
        return True
    if _match_any(msg, _FEE_PATTERNS + ["收费吗", "要钱吗", "花钱吗", "费用呢"]):
        if not _match_any(msg, ["座位", "订单", "票", "航班", "退", "换"]):
            return bool(_get_topic_from_context(mem)) or bool(_get_workflow_from_context(mem))
    if _match_any(msg, _UPGRADE_KW):
        return True
    return False


def _detect_implicit_reference(msg: str, mem: dict) -> str | None:
    if _match_any(msg, _IMPLICIT_ORDER_KW):
        return "order"
    if _match_any(msg, ["我的座位", "坐哪", "坐在"]):
        return "seat"
    if _match_any(msg, _UPGRADE_KW):
        return "upgrade"
    if _detect_followup(msg, mem) and not _match_any(msg, ["order_", "订单号", "哪个", "哪一"]):
        topic = _get_topic_from_context(mem)
        if topic == "seat":
            return "seat"
        elif topic == "refund":
            return "refund"
    return None


def _detect_capability(msg: str, is_fee: bool) -> tuple[str | None, bool]:
    """检测所需能力及是否支持。"""
    # V2.2: 升级已支持，不再标记为 unsupported
    if _match_any(msg, _UPGRADE_KW):
        return None, True
    if _match_any(msg, ["改签", "变更航班", "补差价改签"]):
        return "rebooking", False
    return None, True


# ═══════════════════════════════════════════════════════════════════════════════
# Enhanced detection helpers (V2.0.3)
# ═══════════════════════════════════════════════════════════════════════════════

def _detect_domain_enhanced(msg, is_booking, is_rebooking, is_followup, mem):
    if is_booking:
        return "booking"
    if is_rebooking:
        return "rebooking"
    seat_kw = ["座位", "座", "靠窗", "过道", "中间", "出口排", "换座", "换到", "坐哪", "座位图", "升舱"]
    refund_kw = ["退款", "退票", "退", "取消", "不想要"]
    flight_kw = ["航班", "飞", "起飞", "到达", "几点", "什么时候", "延误", "晚点", "准点"]
    order_kw = ["订单", "票", "order"]

    if any(kw in msg for kw in seat_kw + _UPGRADE_KW):
        return "seat"
    if any(kw in msg for kw in refund_kw):
        return "refund"
    if any(kw in msg for kw in flight_kw) and not any(kw in msg for kw in seat_kw + refund_kw):
        return "flight"
    if any(kw in msg for kw in order_kw):
        return "order"

    # Followup without explicit domain → inherit from session or memory
    if is_followup:
        topic = _get_topic_from_context(mem)
        if topic and topic in ("seat", "refund", "order_flight"):
            return topic if topic != "order_flight" else "order"

    return "unknown"


def _detect_action_type(msg, is_fee, is_policy, is_possibility, is_exec, is_confirm,
                        is_booking, is_rebooking, pending_action, is_followup, mem):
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
    if _match_any(msg, ["换好一点的", "好一点的"]) and is_followup:
        return "preference_request"

    # 升舱费用
    if _match_any(msg, _UPGRADE_KW):
        return "fee_inquiry" if is_fee else "possibility_inquiry"

    # 状态查询
    if _match_any(msg, ["在哪", "是什么", "怎么样", "状态", "查询", "查", "是哪个",
                        "几点飞", "什么时候飞", "哪个航班", "延误", "晚点", "准点"]):
        return "status_query"
    if _match_any(msg, ["从哪", "飞到哪", "飞哪", "几点"]):
        return "status_query"

    if is_fee and is_policy:
        return "policy_question"
    if _match_any(msg, ["取消", "退", "退款", "退票"]):
        return "possibility_inquiry"

    return "unknown"


def _estimate_confidence(msg, domain, action_type, is_followup, mem):
    if domain == "unknown":
        return 0.7 if is_followup and _get_topic_from_context(mem) else 0.5
    if action_type == "unknown":
        return 0.7 if is_followup else 0.6
    if action_type in ("unsupported",):
        return 0.95
    if action_type in ("fee_inquiry", "policy_question", "status_query"):
        return 0.9
    if action_type in ("confirmation", "execute_request"):
        return 0.85
    return 0.75


def _build_notes(msg, domain, action_type, intent, is_fee, is_followup, mem):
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
    if is_followup:
        notes.append(f"followup detected, recent_topic={mem.get('recent_topic', 'unknown')}")
    if _match_any(msg, _UPGRADE_KW) and is_fee:
        notes.append("upgrade quote requested → capability unsupported, route to unsupported_with_context")
    return notes


# ═══════════════════════════════════════════════════════════════════════════════
# Original helpers (unchanged)
# ═══════════════════════════════════════════════════════════════════════════════

def _match_any(text: str, patterns: list[str]) -> bool:
    return any(p in text for p in patterns)


def _infer_intent_level(action_type, is_exec, is_confirm, pending_action):
    if is_confirm and pending_action:
        return "execute"
    if is_exec:
        return "execute"
    if action_type in ("fee_inquiry", "policy_question", "status_query", "unsupported", "unknown"):
        return "query_only"
    if action_type in ("possibility_inquiry", "preference_request"):
        return "need_confirmation"
    return "query_only"


def _parse_seat_preferences(msg):
    return {
        "prefer_window": _match_any(msg, _WINDOW_KW),
        "prefer_aisle": _match_any(msg, _AISLE_KW),
        "avoid_middle": _match_any(msg, _MIDDLE_AVOID_KW),
        "require_exit_row": _match_any(msg, _EXIT_ROW_KW),
    }


def _parse_time_constraints(msg):
    return [m.group(0) for pat in _TIME_PATTERNS if (m := re.search(pat, msg))]


def _parse_dest_constraints(msg):
    return [kw for kw in _DEST_PATTERNS if kw in msg]


def _detect_multi_goal(msg, is_fee, is_policy):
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
