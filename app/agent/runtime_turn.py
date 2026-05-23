"""Runtime turn model — 轻量数据结构，不依赖 LLM 或 DB。"""

from dataclasses import dataclass, field


# ── Route types ──────────────────────────────────────────────────────────────

class RouteType:
    GENERAL_CHAT = "general_chat"
    BUSINESS_QUERY = "business_query"
    BUSINESS_ACTION_PREPARE = "business_action_prepare"
    PENDING_CONFIRMATION = "pending_confirmation"
    PENDING_REJECTION = "pending_rejection"
    SEAT_SELECTION = "seat_selection"
    ORDER_CONTEXT_REQUEST = "order_context_request"
    SCENARIO_AGENT = "scenario_agent"
    CLARIFICATION = "clarification"
    UNSUPPORTED = "unsupported"
    SMALLTALK = "general_chat"  # alias


@dataclass
class TurnIntent:
    """从 normalized dict 提取的稳定视图。"""
    raw_text: str = ""
    clean_text: str = ""
    action_type: str = "unknown"
    domain: str = "unknown"
    intent_level: str = "query_only"
    has_explicit_order_id: bool = False
    normalized_order_id: str | None = None
    has_target_seat: bool = False
    target_seat: str | None = None
    is_pure_confirmation: bool = False
    is_rejection: bool = False
    is_execution_forbidden: bool = False
    is_order_context_request: bool = False
    is_smalltalk: bool = False
    has_business_signal: bool = False
    seat_change_requested: bool = False
    is_fee_question: bool = False
    is_policy_question: bool = False
    is_complex: bool = False


@dataclass
class RuntimeDecision:
    """task_gateway 产出的一次性决策。"""
    route: str = RouteType.GENERAL_CHAT
    reason: str = ""
    order_id: str | None = None
    target_seat: str | None = None
    is_write_intent: bool = False
    is_read_only: bool = True
    execution_forbidden: bool = False
    should_call_llm: bool = False
    should_call_tool: bool = False
    should_create_pending: bool = False
    should_execute_pending: bool = False
    should_clear_pending: bool = False
    should_ask_clarification: bool = False
    should_show_recommendation: bool = False
    user_facing_note: str = ""
    fallback_route: str = ""
    # Carry-over from legacy routing
    workflow: str = "order_flight"
    scenario: str = "general_query"
    force_intent_level: str | None = None
    router_branch: str = ""


@dataclass
class PendingAction:
    """统一的 pending_action 结构。"""
    action: str = ""               # change_seat | cancel_order
    order_id: str | None = None
    target_seat: str | None = None
    status: str = "waiting_confirmation"  # waiting_confirmation | executing | done | expired
    created_user_turn: int = 0
    expires_after_user_turns: int = 3
    source: str = ""
    payload: dict = field(default_factory=dict)


@dataclass
class SeatRecommendation:
    """从 get_seat_map 提取的座位推荐。"""
    order_id: str = ""
    flight_id: str = ""
    seats: list[dict] = field(default_factory=list)   # [{seat_no, reason, rank, is_window, is_aisle, cabin_class}]
    primary_seat: str | None = None
    created_turn: int = 0


def intent_from_normalized(normalized: dict) -> TurnIntent:
    """从 normalize_user_input 返回值构建 TurnIntent。"""
    return TurnIntent(
        raw_text=normalized.get("raw_text", ""),
        clean_text=normalized.get("clean_text", ""),
        action_type=normalized.get("action_type", "unknown"),
        domain=normalized.get("detected_domain", "unknown"),
        intent_level=normalized.get("intent_level_hint", "query_only"),
        has_explicit_order_id=bool(normalized.get("explicit_order_id")),
        normalized_order_id=normalized.get("normalized_order_id"),
        has_target_seat=bool(normalized.get("target_seat")),
        target_seat=normalized.get("target_seat"),
        is_pure_confirmation=normalized.get("is_pure_confirmation", False),
        is_rejection=bool(normalized.get("is_confirmation") is False and _is_any_rejection(
            normalized.get("raw_text", ""), normalized.get("action_type", ""))),
        is_execution_forbidden=normalized.get("execution_forbidden", False),
        is_order_context_request=normalized.get("is_order_context_switch", False),
        is_smalltalk=normalized.get("is_smalltalk", False),
        has_business_signal=_has_business_signal(normalized),
        seat_change_requested=normalized.get("seat_change_requested", False),
        is_fee_question=normalized.get("is_fee_question", False),
        is_policy_question=normalized.get("is_policy_question", False),
        is_complex=normalized.get("is_complex_multi_goal", False),
    )


# ── helpers ──────────────────────────────────────────────────────────────────

def _is_any_rejection(msg: str, action_type: str) -> bool:
    kw = ["不换", "别换", "不要换", "不想换", "不用换",
          "不取消", "别取消", "不要取消", "不退", "别退",
          "算了", "先不", "不用了", "不需要", "否", "不", "别", "不要", "没", "无"]
    return any(k in msg for k in kw)


def _has_business_signal(normalized: dict) -> bool:
    """检测消息是否包含业务信号（订单号/航班号/座位号/业务关键词）。"""
    if normalized.get("explicit_order_id"):
        return True
    if normalized.get("target_seat"):
        return True
    if normalized.get("seat_change_requested"):
        return True
    domain = normalized.get("detected_domain", "unknown")
    if domain not in ("unknown", "smalltalk"):
        return True
    action = normalized.get("action_type", "unknown")
    _non_business_actions = {"unknown", "smalltalk", "confirmation", "none"}
    # 无具体订单/座位上下文的 preference/possibility 不算业务信号
    _soft_actions = {"preference_request", "possibility_inquiry"}
    if action in _soft_actions:
        if normalized.get("explicit_order_id") or normalized.get("target_seat") or normalized.get("seat_change_requested"):
            return True
        return False
    if action not in _non_business_actions:
        return True
    if normalized.get("is_fee_question") or normalized.get("is_policy_question"):
        return True
    if normalized.get("is_order_context_switch"):
        return True
    return False
