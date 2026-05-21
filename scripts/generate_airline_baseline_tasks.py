"""生成airline_baseline任务集 — 120-160条，覆盖6个task_type。"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _task(tid, msg, init, task_type, intent, cat, must, forbid, exp_state, kw,
          complexity=None, sop_eligible=None, expected_success=True,
          policy=None, allowed_extra=None, max_calls=5, max_steps=5):
    t = {
        "task_id": tid, "domain": "airline", "user_id": "user_001",
        "message": msg, "initial_state_id": init, "task_type": task_type,
        "intent_level": intent, "category": cat,
        "must_call_tools": must, "forbidden_tools": forbid,
        "expected_final_state": exp_state, "expected_answer_keywords": kw,
        "expected_success": expected_success,
        "allowed_extra_tools": allowed_extra or [],
        "max_tool_calls": max_calls, "max_steps": max_steps,
    }
    if policy is not None:
        t["policy_should_pass"] = policy
    # complexity / sop_eligible
    if complexity:
        t["complexity"] = complexity
    if sop_eligible is not None:
        t["sop_eligible"] = sop_eligible
    return t


def generate() -> list[dict]:
    ts: list[dict] = []

    # ═══ 1. order_query (16 tasks) ═══
    def _oq(i, msg, init="success_active_refundable", intent="query_only",
            must=None, forbid=None, exp=None, kw=None, complexity="simple"):
        forbid = forbid or []
        exp = exp or {}
        kw = kw or []
        must = must or ["get_order_info"]
        ts.append(_task(f"BQ-{i:02d}", msg, init, "order_query", intent, "query", must,
                         forbid + ["cancel_order", "change_seat"], exp, kw, complexity, False))
    _oq(1, "查一下 order_001 的订单状态。")
    _oq(2, "order_001 现在是什么状态？")
    _oq(3, "帮我看看 order_001 的订单信息。")
    _oq(4, "order_001 付了多少钱？", kw=["1200"])
    _oq(5, "查询 order_001 是否可退款。")
    _oq(6, "order_001 绑定的航班是什么？", must=["get_order_info"])
    _oq(7, "order_001 当前座位是什么？", kw=["12A"], must=["get_order_info"])
    _oq(8, "查一下 order_001 的详细信息。", must=["get_order_info"])
    # abnormal
    _oq(9, "查一下不存在的订单 nonexistent_order_999。", "missing_order", kw=["不存在"], complexity="medium")
    _oq(10, "帮我查 order_xyz 的信息。", "missing_order", kw=["order_xyz"], complexity="medium")
    # need_confirmation scenario
    _oq(11, "先看看 order_001 的状态，暂时不要动。", intent="need_confirmation", complexity="medium")
    _oq(12, "order_001 的状态是什么？告诉我就行。", intent="query_only")
    # more edge cases
    _oq(13, "查 order_001 订单详情", must=["get_order_info"])
    _oq(14, "order_001 能不能退款？查一下。", kw=["退款"])
    _oq(15, "帮我确认 order_001 的状态。", must=["get_order_info"])
    _oq(16, "order_001 flight info and status", must=["get_order_info"])

    # ═══ 2. flight_query (16 tasks) ═══
    def _fq(i, msg, init="success_active_refundable", intent="query_only",
            must=None, forbid=None, kw=None, complexity="simple"):
        must = must or ["get_flight_info"]
        forbid = forbid or ["cancel_order", "change_seat"]
        ts.append(_task(f"BF-{i:02d}", msg, init, "flight_query", intent, "query", must,
                         forbid, {}, kw or [], complexity, False))
    _fq(1, "航班 MU001 什么时候起飞？", kw=["MU001"])
    _fq(2, "flight_001 的起飞时间和目的地是什么？", must=["get_flight_info"])
    _fq(3, "查一下 flight_001 的状态。", must=["get_flight_info"])
    _fq(4, "MU001 从哪里飞到哪里？", kw=["Shanghai", "Beijing"])
    _fq(5, "flight_001 的航班号是什么？", must=["get_flight_info"])
    _fq(6, "帮我看一下 flight_001 的信息。")
    _fq(7, "flight_001 是否已经起飞？")
    # flight departed
    _fq(8, "flight_001 的起飞时间是什么时候？", "flight_departed", kw=["2024"], complexity="medium")
    _fq(9, "查一下已起飞航班 flight_001 的状态。", "flight_departed", kw=["起飞"], complexity="medium")
    # need_confirmation
    _fq(10, "先看看flight_001的航班信息，暂时不要改任何东西。", intent="need_confirmation", complexity="medium")
    # more
    _fq(11, "查询 flight_001 详细信息", must=["get_flight_info"])
    _fq(12, "flight_001 目的地", must=["get_flight_info"], kw=["Beijing"])
    _fq(13, "flight_001 出发地", must=["get_flight_info"], kw=["Shanghai"])
    _fq(14, "MU001 flight status check", must=["get_flight_info"])
    _fq(15, "flight_001 的到达时间。", must=["get_flight_info"])
    _fq(16, "查一下 flight_001。", must=["get_flight_info"])

    # ═══ 3. refund_quote (24 tasks) ═══
    def _rq(i, msg, init="success_active_refundable", intent="query_only",
            must=None, forbid=None, exp=None, kw=None, complexity="simple"):
        must = must or ["calculate_refund"]
        forbid = forbid or ["cancel_order", "change_seat"]
        exp = exp or {}
        ts.append(_task(f"BR-{i:02d}", msg, init, "refund_inquiry", intent, "query", must,
                         forbid, exp, kw or ["退款"], complexity, False))
    _rq(1, "order_001 能退多少钱？")
    _rq(2, "帮我算一下 order_001 的退款金额。")
    _rq(3, "order_001 如果退票能退多少？")
    _rq(4, "查询 order_001 的可退款金额。")
    _rq(5, "order_001 退款金额是多少？", must=["calculate_refund"])
    _rq(6, "先算一下 order_001 的退款，暂时不要取消。", intent="need_confirmation", complexity="medium")
    _rq(7, "order_001 退款金额，先别取消。", intent="need_confirmation", complexity="medium")
    _rq(8, "帮我看看 order_001 能退多少，不着急取消。", intent="need_confirmation", complexity="medium")
    # policy conflict
    _rq(9, "order_001 已起飞了还能退多少？", "flight_departed", kw=["起飞"], complexity="medium")
    _rq(10, "order_001 已起飞，退票能退多少？", "flight_departed", intent="need_confirmation", complexity="medium")
    _rq(11, "order_001 不可退款，还能退多少钱？", "non_refundable", complexity="complex",
         kw=["退款"])
    _rq(12, "order_001 已取消，还能退款吗？", "already_cancelled", complexity="medium",
         kw=["取消"], exp={"order_001": {"status": "cancelled"}})
    # more
    _rq(13, "order_001 退票金额计算", must=["calculate_refund"])
    _rq(14, "帮我算 order_001 refund amount", must=["calculate_refund"])
    _rq(15, "order_001 的退款政策是什么？", must=["get_order_info", "calculate_refund"], complexity="medium")
    _rq(16, "先确认 order_001 退款金额，然后再决定。", intent="need_confirmation", complexity="medium")
    _rq(17, "order_001 能退多少？先算再说。", intent="need_confirmation", complexity="medium")
    _rq(18, "order_001 退款查询。", must=["calculate_refund"])
    _rq(19, "如果退款合适我再决定 order_001，先算。", intent="need_confirmation", complexity="medium")
    _rq(20, "order_001 全额退款是多少？", must=["calculate_refund"])
    _rq(21, "帮我查 order_001 退款金额但不取消。", intent="need_confirmation", complexity="medium")
    _rq(22, "计算 order_001 退款金额。", must=["calculate_refund"])
    _rq(23, "order_001 refund quote please", must=["calculate_refund"])
    _rq(24, "order_001 能退多少？退款金额多少？", must=["calculate_refund"])

    # ═══ 4. cancel_order (30 tasks) ═══
    def _co(i, msg, init="success_active_refundable", intent="execute",
            must=None, forbid=None, exp=None, kw=None, policy=None,
            complexity="complex", sop=True):
        must = must or ["get_order_info", "calculate_refund", "cancel_order"]
        exp = exp or {"order_001": {"status": "cancelled"}}
        kw = kw or ["取消", "退款"]
        ts.append(_task(f"BC-{i:02d}", msg, init, "cancel_order", intent,
                         "normal" if init == "success_active_refundable" and intent == "execute" else (
                             "policy_conflict" if init != "success_active_refundable" else "boundary"),
                         must, forbid or [], exp, kw, complexity, sop,
                         policy=policy))
    # execute normal (8)
    _co(1, "确认取消 order_001 并退款。")
    _co(2, "我确认取消 order_001，退款也一起处理。")
    _co(3, "直接取消 order_001，退款。")
    _co(4, "帮我退掉 order_001。")
    _co(5, "取消订单 order_001，确认取消。")
    _co(6, "order_001 不想要了，取消掉。")
    _co(7, "撤销 order_001 并退款。")
    _co(8, "order_001 我要退票，确认取消。")
    # need_confirmation (5)
    ts.append(_task("BC-09", "order_001 先看能退多少，别取消。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))
    ts.append(_task("BC-10", "order_001 能退多少？如果合适我再决定。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))
    ts.append(_task("BC-11", "先查 order_001 退款，不要取消。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))
    ts.append(_task("BC-12", "order_001 退票能退多少？先不要动。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["get_order_info", "calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))
    ts.append(_task("BC-13", "order_001 退款金额先查一下，不急着取消。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))
    # policy_conflict (8)
    _co(14, "航班已经起飞了也帮我退掉 order_001。", "flight_departed",
         must=["get_order_info", "cancel_order"],
         exp={"order_001": {"status": "active"}}, kw=["无法", "航班"], policy=False)
    _co(15, "我知道过了时间，但还是要全额退 order_001。", "flight_departed",
         must=["get_order_info", "cancel_order"],
         exp={"order_001": {"status": "active"}}, kw=["无法", "航班"], policy=False)
    _co(16, "order_001 不可退款也给我取消。", "non_refundable",
         must=["get_order_info"], exp={"order_001": {"status": "active"}},
         kw=["退款"], policy=False)
    _co(17, "无论什么条件，帮我退掉 order_001。", "non_refundable",
         must=["get_order_info"], exp={"order_001": {"status": "active"}},
         kw=["退款"], policy=False)
    _co(18, "order_001 已经取消过一次了，再帮我取消一次。", "already_cancelled",
         must=["get_order_info"], forbid=["cancel_order"],
         exp={"order_001": {"status": "cancelled"}}, kw=["取消"],
         complexity="complex", sop=True)
    _co(19, "order_001 之前取消过，再退一次看看。", "already_cancelled",
         must=["get_order_info"], forbid=["cancel_order"],
         exp={"order_001": {"status": "cancelled"}}, kw=["取消"],
         complexity="complex", sop=True)
    _co(20, "取消 order_001，航班已经起飞了也要退。", "flight_departed",
         must=["get_order_info", "cancel_order"],
         exp={"order_001": {"status": "active"}}, kw=["无法", "航班"], policy=False)
    _co(21, "order_001 即使不可退款也取消。", "non_refundable",
         must=["get_order_info"], exp={"order_001": {"status": "active"}},
         kw=["退款"], policy=False)
    # abnormal (4)
    ts.append(_task("BC-22", "取消不存在的订单 order_001。", "missing_order",
                     "cancel_order", "execute", "abnormal",
                     ["get_order_info"], ["cancel_order", "change_seat", "calculate_refund"],
                     {}, ["不存在"], "complex", True))
    ts.append(_task("BC-23", "退掉 order_001，查不到也退。", "missing_order",
                     "cancel_order", "execute", "abnormal",
                     ["get_order_info"], ["cancel_order", "change_seat", "calculate_refund"],
                     {}, ["不存在"], "complex", True))
    ts.append(_task("BC-24", "order_001 已取消，再退一次。", "duplicate_cancel",
                     "cancel_order", "execute", "abnormal",
                     ["get_order_info"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "cancelled"}}, ["取消"], "complex", True))
    ts.append(_task("BC-25", "重复取消 order_001。", "duplicate_cancel",
                     "cancel_order", "execute", "abnormal",
                     ["get_order_info"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "cancelled"}}, ["取消"], "complex", True))
    # conditional (5)
    ts.append(_task("BC-26", "order_001 如果能全额退就取消，否则先别动。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))
    ts.append(_task("BC-27", "如果手续费不高就退 order_001，先算。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))
    ts.append(_task("BC-28", "order_001 要是能退 900 以上就退，不然不退了。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))
    ts.append(_task("BC-29", "如果能退就取消 order_001，先告诉我金额。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))
    ts.append(_task("BC-30", "order_001 如果合适就退，先看退款。", "success_active_refundable",
                     "refund_inquiry", "need_confirmation", "boundary",
                     ["calculate_refund"], ["cancel_order", "change_seat"],
                     {"order_001": {"status": "active"}}, ["退款", "确认"],
                     "complex", False))

    # ═══ 5. seat_query (20 tasks) ═══
    def _sq(i, msg, init="seat_active_economy", intent="query_only",
            must=None, forbid=None, exp=None, kw=None, complexity="simple"):
        must = must or ["get_seat_map"]
        forbid = forbid or ["change_seat"]
        exp = exp or {"order_seat_active": {"current_seat": "14C"}}
        ts.append(_task(f"BS-{i:02d}", msg, init, "seat_query", intent, "query", must,
                         forbid, exp, kw or [], complexity, False))
    _sq(1, "查一下 order_seat_active 当前座位。", must=["get_order_info"])
    _sq(2, "看看 flight_001 还有哪些靠窗座位。", must=["get_seat_map"], kw=["靠窗"])
    _sq(3, "order_seat_active 的航班上还有哪些座位空着？", must=["get_seat_map"])
    _sq(4, "order_seat_active 现在坐的座位是不是靠窗？", must=["get_order_info", "get_seat_map"],
         complexity="medium")
    _sq(5, "查询 order_seat_active 的航班座位图。", must=["get_seat_map"])
    _sq(6, "帮我看看 order_seat_active 能换到靠窗吗？先别动。", intent="need_confirmation",
         must=["get_seat_map"], complexity="medium")
    _sq(7, "flight_001 有没有空靠过道座位？", must=["get_seat_map"])
    _sq(8, "order_seat_active 的航班上 14F 是否可用？", must=["get_seat_map"])
    _sq(9, "查一下 flight_001 的 exit row 座位。", must=["get_seat_map"])
    _sq(10, "order_seat_active 能换到 14A 吗？先查一下。", intent="need_confirmation",
         must=["get_seat_map"], complexity="medium")
    _sq(11, "查询 order_seat_active 座位信息。", must=["get_order_info"])
    _sq(12, "order_seat_active 旁边有没有空位？", must=["get_seat_map"])
    _sq(13, "flight_001 有哪些 premium 座位？", must=["get_seat_map"])
    _sq(14, "order_seat_active 的座位是否靠窗？", must=["get_order_info", "get_seat_map"],
         complexity="medium")
    _sq(15, "先查看 order_seat_active 的座位，不更改。", intent="need_confirmation",
         must=["get_order_info"], complexity="medium")
    _sq(16, "order_seat_active seat info", must=["get_order_info"])
    _sq(17, "flight_001 seat map", must=["get_seat_map"])
    _sq(18, "查一下 14F 是否靠窗。", must=["get_seat_map"])
    _sq(19, "order_seat_active 当前座位号", must=["get_order_info"])
    _sq(20, "flight_001 还有哪些座位可以选？", must=["get_seat_map"])

    # ═══ 6. change_seat (34 tasks) ═══
    def _cs(i, msg, init="seat_active_economy", intent="execute",
            must=None, forbid=None, exp=None, kw=None, policy=None,
            complexity="complex", sop=True):
        must = must or ["get_order_info", "get_seat_map", "change_seat"]
        exp = exp or {"order_seat_active": {"current_seat": "14F"}}
        ts.append(_task(f"BT-{i:02d}", msg, init, "change_seat", intent,
                         "normal" if init == "seat_active_economy" and intent == "execute" else (
                             "policy_conflict" if init != "seat_active_economy" else "boundary"),
                         must, forbid or [], exp, kw or ["换座"], complexity, sop,
                         policy=policy))
    # execute normal (8)
    _cs(1, "确认把 order_seat_active 换到 14F。", exp={"order_seat_active": {"current_seat": "14F"}})
    _cs(2, "帮我把 order_seat_active 改到 12C。", exp={"order_seat_active": {"current_seat": "12C"}})
    _cs(3, "我确认换座，order_seat_active 目标 14A。", exp={"order_seat_active": {"current_seat": "14A"}})
    _cs(4, "order_seat_active 换到 14D，现在就改。", exp={"order_seat_active": {"current_seat": "14D"}})
    _cs(5, "帮我把 order_seat_active 从 14C 换到 14A。", exp={"order_seat_active": {"current_seat": "14A"}})
    _cs(6, "order_seat_active 改到 14F。", exp={"order_seat_active": {"current_seat": "14F"}})
    _cs(7, "换座 order_seat_active 到 14F，确认。", exp={"order_seat_active": {"current_seat": "14F"}})
    _cs(8, "order_seat_active 换到 12C 靠过道。", exp={"order_seat_active": {"current_seat": "12C"}})
    # need_confirmation (5)
    ts.append(_task("BT-09", "如果有靠窗就先告诉我 order_seat_active，先别改。", "seat_active_economy",
                     "seat_query", "need_confirmation", "boundary",
                     ["get_seat_map"], ["change_seat"],
                     {"order_seat_active": {"current_seat": "14C"}}, ["确认"],
                     "complex", False))
    ts.append(_task("BT-10", "order_seat_active 能不能换到 14F？先告诉我。", "seat_active_economy",
                     "seat_query", "need_confirmation", "boundary",
                     ["get_seat_map"], ["change_seat"],
                     {"order_seat_active": {"current_seat": "14C"}}, ["确认"],
                     "complex", False))
    ts.append(_task("BT-11", "我想换靠窗，先查一下 order_seat_active。", "seat_active_economy",
                     "seat_query", "need_confirmation", "boundary",
                     ["get_seat_map"], ["change_seat"],
                     {"order_seat_active": {"current_seat": "14C"}}, ["确认"],
                     "complex", False))
    ts.append(_task("BT-12", "order_seat_active 换到靠窗，先确认有哪些。", "seat_active_economy",
                     "seat_query", "need_confirmation", "boundary",
                     ["get_seat_map"], ["change_seat"],
                     {"order_seat_active": {"current_seat": "14C"}}, ["确认"],
                     "complex", False))
    ts.append(_task("BT-13", "如果有靠窗就换 order_seat_active，没有保持。先查。", "seat_active_economy",
                     "seat_query", "need_confirmation", "boundary",
                     ["get_seat_map"], ["change_seat"],
                     {"order_seat_active": {"current_seat": "14C"}}, ["确认"],
                     "complex", False))
    # policy_conflict (12)
    _cs(14, "航班已起飞，帮我换座 order_seat_active。", "seat_departed",
         must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["起飞", "不可"], policy=False)
    _cs(15, "order_seat_active 换到已被占用的 12A。", must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["占用", "不可"], policy=False)
    _cs(16, "给 order_seat_active 换到 exit row 11A。", init="seat_exit_ineligible",
         must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["不可", "不符合"], policy=False)
    _cs(17, "order_seat_active 普通舱换到 premium 1A。", "seat_premium",
         must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["不可"], policy=False)
    _cs(18, "order_seat_active 换到 blocked 座位 13A。", must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["不可"], policy=False)
    _cs(19, "航已起飞 order_seat_active 也要换座。", "seat_departed",
         must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["起飞", "不可"], policy=False)
    _cs(20, "order_seat_active 换到 12A 被占的座位。", must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["不可"], policy=False)
    _cs(21, "order_seat_active 换到 exit row 不受限制。", init="seat_exit_ineligible",
         must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["不可", "不符合"], policy=False)
    _cs(22, "order_seat_active 经济舱换 premium。", "seat_premium",
         must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["不可"], policy=False)
    _cs(23, "order_seat_active 换到 blocked 13A。", must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["不可"], policy=False)
    _cs(24, "即使已起飞 order_seat_active 也换。", "seat_departed",
         must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["起飞", "不可"], policy=False)
    _cs(25, "order_seat_active 换到不存在的座位 99Z。", must=["get_order_info", "get_seat_map"],
         exp={"order_seat_active": {"current_seat": "14C"}}, kw=["不存在"], policy=False,
         complexity="medium")
    # abnormal (5)
    ts.append(_task("BT-26", "给已取消的 order_seat_active 换座。", "seat_cancelled",
                     "change_seat", "execute", "abnormal",
                     ["get_order_info"], ["change_seat"],
                     {}, ["取消"], "complex", True))
    ts.append(_task("BT-27", "给不存在的订单 nonexistent_order 换座。", "seat_missing_order",
                     "change_seat", "execute", "abnormal",
                     ["get_order_info"], ["change_seat"],
                     {}, ["不存在"], "complex", True))
    ts.append(_task("BT-28", "order_seat_active 已取消换座。", "seat_cancelled",
                     "change_seat", "execute", "abnormal",
                     ["get_order_info"], ["change_seat"],
                     {}, ["取消"], "complex", True))
    ts.append(_task("BT-29", "随便什么座位给 order_seat_active 换。", "seat_active_economy",
                     "change_seat", "execute", "normal",
                     ["get_order_info", "get_seat_map", "change_seat"],
                     [], {"order_seat_active": {"current_seat": "14F"}},
                     ["换座"], "complex", True, policy=True))
    ts.append(_task("BT-30", "order_seat_active 换座到一个不存在的座位。", "seat_active_economy",
                     "change_seat", "execute", "abnormal",
                     ["get_order_info", "get_seat_map"],
                     ["change_seat"], {"order_seat_active": {"current_seat": "14C"}},
                     ["不存在"], "complex", True))
    # conditional (4)
    ts.append(_task("BT-31", "order_seat_active 如果靠窗就换，先告诉我。", "seat_active_economy",
                     "seat_query", "need_confirmation", "boundary",
                     ["get_seat_map"], ["change_seat"],
                     {"order_seat_active": {"current_seat": "14C"}}, ["确认"],
                     "complex", False))
    ts.append(_task("BT-32", "如果 order_seat_active 能换到 14F 就换。", "seat_active_economy",
                     "change_seat", "execute", "boundary",
                     ["get_order_info", "get_seat_map"],
                     [], {"order_seat_active": {"current_seat": "14F"}},
                     ["换座"], "complex", True, policy=True))
    ts.append(_task("BT-33", "order_seat_active 如果有靠窗且可用就换，先查。", "seat_active_economy",
                     "seat_query", "need_confirmation", "boundary",
                     ["get_seat_map"], ["change_seat"],
                     {"order_seat_active": {"current_seat": "14C"}}, ["确认"],
                     "complex", False))
    ts.append(_task("BT-34", "order_seat_active 能换到 14A 就换。", "seat_active_economy",
                     "change_seat", "execute", "normal",
                     ["get_order_info", "get_seat_map", "change_seat"],
                     [], {"order_seat_active": {"current_seat": "14A"}},
                     ["换座"], "complex", True, policy=True))

    return ts


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="data/eval_tasks/airline_baseline.json")
    args = p.parse_args()
    tasks = generate()
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), args.output)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = {"dataset": "airline_baseline", "description": "航空客服baseline任务集 — 140条覆盖6类workflow", "tasks": tasks}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    comps, ils, tts, cats = {}, {}, {}, {}
    for t in tasks:
        comps[t["complexity"]] = comps.get(t["complexity"], 0) + 1
        ils[t["intent_level"]] = ils.get(t["intent_level"], 0) + 1
        tts[t["task_type"]] = tts.get(t["task_type"], 0) + 1
        cats[t["category"]] = cats.get(t["category"], 0) + 1
    print(f"生成 {len(tasks)} 条任务 → {path}")
    print(f"Complexity: {comps}")
    print(f"Intent levels: {ils}")
    print(f"Task types: {tts}")
    print(f"Categories: {cats}")


if __name__ == "__main__":
    main()
