"""Recommendation Manager — 推荐必须是 session 状态，不只是 LLM 回复中的文字。"""


# ── 提取 ──────────────────────────────────────────────────────────────────────

def extract_seat_recommendations(
    tool_results: dict, session: dict, user_message: str = "",
) -> dict | None:
    """从 get_seat_map 工具结果中提取座位推荐。

    只从真实工具结果提取，不从 LLM 回复文本解析。
    """
    seat_map = tool_results.get("get_seat_map", {})
    if not seat_map or seat_map.get("status") != "ok":
        return None

    data = seat_map.get("data", {})
    seats = data.get("seats", [])
    if not seats:
        return None

    current_seat = data.get("current_seat", session.get("last_seat", ""))
    order_id = session.get("last_order_id", "")
    flight_id = data.get("flight_id", "")

    available = [s for s in seats if s.get("status") == "available"
                 and s.get("seat_no") != current_seat]
    if not available:
        available = [s for s in seats if s.get("status") == "available"]

    # 偏好排序
    prefer_window = any(kw in user_message for kw in ["靠窗", "窗", "window"])
    prefer_aisle = any(kw in user_message for kw in ["过道", "走道", "aisle"])
    avoid_middle = any(kw in user_message for kw in ["中间", "不要中间"])

    ranked: list[dict] = []
    for i, s in enumerate(available[:10]):
        score = 0
        reason_parts = []
        if prefer_window and s.get("is_window"):
            score += 3
            reason_parts.append("靠窗")
        if prefer_aisle and s.get("is_aisle"):
            score += 3
            reason_parts.append("过道")
        if avoid_middle and s.get("is_window", False) is False and s.get("is_aisle", False) is False:
            score -= 2
        if s.get("cabin_class") == session.get("last_cabin_class", ""):
            score += 1
        if s.get("is_exit_row"):
            score += 1
            reason_parts.append("出口排")
        ranked.append({
            "seat_no": s.get("seat_no", ""),
            "reason": ", ".join(reason_parts) if reason_parts else "可用",
            "rank": i + 1,
            "score": score,
            "is_window": s.get("is_window", False),
            "is_aisle": s.get("is_aisle", False),
            "cabin_class": s.get("cabin_class", ""),
        })

    ranked.sort(key=lambda x: (-x["score"], x["rank"]))

    primary = None
    if ranked:
        primary = ranked[0]["seat_no"]
        session["last_recommended_seat"] = primary

    return {
        "type": "seat",
        "order_id": order_id,
        "flight_id": flight_id,
        "seats": ranked[:5],
        "primary_seat": primary,
        "created_turn": session.get("turn", 0),
    }


# ── 保存 ──────────────────────────────────────────────────────────────────────

def save_recommendations(session: dict, recommendations: dict) -> None:
    session["last_recommendations"] = recommendations
    if recommendations.get("primary_seat"):
        session["last_recommended_seat"] = recommendations["primary_seat"]


# ── 读取 ──────────────────────────────────────────────────────────────────────

def get_last_recommendations(session: dict) -> dict | None:
    return session.get("last_recommendations")


def get_primary_recommendation(session: dict) -> str | None:
    recs = get_last_recommendations(session)
    if recs:
        return recs.get("primary_seat")
    return session.get("last_recommended_seat")


# ── 解析隐式推荐引用 ──────────────────────────────────────────────────────────

def resolve_implicit_recommendation(session: dict, message: str) -> dict:
    """解析"换你推荐的那个"类隐式引用。

    返回 {resolved: bool, primary_seat?, seats?, answer?}。
    """
    recs = get_last_recommendations(session)
    if not recs:
        # 退到 legacy last_recommended_seat
        legacy = session.get("last_recommended_seat")
        if legacy and session.get("last_order_id"):
            return {
                "resolved": True,
                "primary_seat": legacy,
                "seats": [{"seat_no": legacy}],
                "order_id": session["last_order_id"],
            }
        return {
            "resolved": False,
            "answer": "我还没有为你推荐过可选座位。请先提供订单号，我可以帮你查询真实可用座位。",
        }

    seats = recs.get("seats", [])
    primary = recs.get("primary_seat")
    order_id = recs.get("order_id") or session.get("last_order_id")

    if not order_id:
        return {
            "resolved": False,
            "answer": "请先提供订单号，例如 order_001。我会根据订单为你推荐座位。",
        }

    if len(seats) == 1 or (primary and len(seats) <= 1):
        return {
            "resolved": True,
            "primary_seat": primary or seats[0]["seat_no"],
            "seats": seats,
            "order_id": order_id,
        }

    # 多个推荐
    rec_list = "、".join(s["seat_no"] for s in seats[:5])
    return {
        "resolved": False,
        "seats": seats,
        "primary_seat": primary,
        "order_id": order_id,
        "answer": f"我之前推荐了 {rec_list}。请明确选择一个座位。",
    }


# ── 解析直接座位选择 ──────────────────────────────────────────────────────────

def resolve_seat_selection(session: dict, target_seat: str) -> dict:
    """用户直接提供座位号（如 "14A"）时的状态解析。

    返回 {resolved, order_id?, answer?}。
    """
    order_id = session.get("last_order_id")
    if not order_id:
        return {
            "resolved": False,
            "answer": f"你想换到 {target_seat}。请先提供订单号，例如 order_001。",
        }
    return {
        "resolved": True,
        "order_id": order_id,
        "target_seat": target_seat,
    }


# ── 座位选择创建 pending ──────────────────────────────────────────────────────

def build_seat_selection_pending(session: dict, order_id: str, target_seat: str) -> dict:
    """为座位选择创建 pending，不执行。"""
    from app.agent.pending_manager import create_pending
    return create_pending(
        session, "change_seat", order_id, target_seat,
        source="seat_selection", expires_after=3,
    )
