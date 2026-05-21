"""SOP Query Builder — 从任务 message/intent_level/category 构造 SOPSearchQuery。"""
from app.sop.schema import SOPSearchQuery


def build_sop_query_from_task(
    message: str,
    intent_level: str | None = None,
    category: str | None = None,
    domain: str = "airline",
    top_k: int = 2,
) -> SOPSearchQuery:
    """从任务信息构造 SOPSearchQuery。第一版用轻量规则推断 task_type。"""
    msg = message or ""

    # 推断 task_type
    task_type: str | None = None

    has_cancel = any(kw in msg for kw in ["取消", "退票", "退掉", "不想要"])
    has_refund = any(kw in msg for kw in ["退款", "退多少钱", "能退多少", "可退"])
    has_flight = any(kw in msg for kw in ["航班", "起飞", "到达"])
    has_order = any(kw in msg for kw in ["订单", "order_"])
    has_inquiry = any(kw in msg for kw in ["能退多少", "看看", "先", "多少钱", "查", "状态",
                                           "看看", "帮我看", "帮我查", "查看"])

    if has_cancel:
        if intent_level == "need_confirmation" and has_inquiry:
            task_type = "refund_inquiry"
        else:
            task_type = "cancel_order"
    elif has_refund:
        if intent_level == "execute":
            task_type = "cancel_order"
        else:
            task_type = "refund_inquiry"
    elif has_flight:
        task_type = "flight_lookup"
    elif has_order:
        task_type = "order_lookup"

    return SOPSearchQuery(
        domain=domain,
        task_type=task_type,
        intent_level=intent_level,
        category=category,
        top_k=top_k,
    )
