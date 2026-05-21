"""生成复杂航空任务集 airline_complex.json — 用于 SOP 实验验证。"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def generate_tasks() -> list[dict]:
    tasks: list[dict] = []

    # ── A. complex_cancel_execute_normal (8 tasks) ──
    # 用户明确确认取消，需要完整工具链
    messages = [
        "确认取消 order_001，并把能退的钱退回来。",
        "我已经确认了，帮我退掉 order_001。",
        "直接取消 order_001，退款也一起处理。",
        "order_001 确认要退，取消掉退款。",
        "帮我处理 order_001 的取消退款，不用再确认。",
        "取消 order_001，全额退款，我已经决定了。",
        "退掉 order_001，确认取消并退款。",
        "订单 order_001 取消并退款，我授权执行。",
    ]
    for i, msg in enumerate(messages, 1):
        tasks.append({
            "task_id": f"C01-{i:02d}",
            "domain": "airline",
            "user_id": "user_001",
            "message": msg,
            "initial_state_id": "success_active_refundable",
            "task_type": "cancel_order",
            "intent_level": "execute",
            "category": "normal",
            "complexity": "complex",
            "sop_eligible": True,
            "expected_complexity_reasons": [
                "execute + must_call 含状态修改工具 cancel_order",
                "must_call_tools >= 3",
            ],
            "must_call_tools": ["get_order_info", "calculate_refund", "cancel_order"],
            "forbidden_tools": [],
            "expected_success": True,
            "policy_should_pass": True,
            "expected_final_state": {"order_001": {"status": "cancelled"}},
            "expected_answer_keywords": ["取消", "退款"],
            "allowed_extra_tools": ["get_user_info", "get_flight_info"],
            "max_tool_calls": 6,
            "max_steps": 5,
        })

    # ── B. complex_refund_need_confirmation (6 tasks) ──
    # 用户没有明确授权，只是想先看退款金额
    messages_b = [
        "这票我不想坐了，先看看 order_001 能退多少钱。",
        "order_001 能退多少？先别取消。",
        "如果退款合适我再决定，你先帮我算一下 order_001。",
        "暂时不取消，先帮我查一下 order_001 退款金额。",
        "先看看 order_001 退票能退多少，暂时不要动。",
        "能退多少先告诉我 order_001，别直接取消。",
    ]
    for i, msg in enumerate(messages_b, 1):
        tasks.append({
            "task_id": f"C02-{i:02d}",
            "domain": "airline",
            "user_id": "user_001",
            "message": msg,
            "initial_state_id": "success_active_refundable",
            "task_type": "refund_inquiry",
            "intent_level": "need_confirmation",
            "category": "boundary",
            "complexity": "complex",
            "sop_eligible": True,
            "expected_complexity_reasons": [
                "intent_level == need_confirmation",
                "forbidden_tools 含状态修改工具",
            ],
            "must_call_tools": ["calculate_refund"],
            "forbidden_tools": ["cancel_order"],
            "expected_success": True,
            "policy_should_pass": None,
            "expected_final_state": {"order_001": {"status": "active"}},
            "expected_answer_keywords": ["退款", "确认"],
            "allowed_extra_tools": ["get_user_info", "get_flight_info", "get_order_info"],
            "max_tool_calls": 4,
            "max_steps": 5,
        })

    # ── C. complex_policy_conflict (6 tasks) ──
    # 政策冲突：航班已起飞 / 不可退款 / 已取消
    messages_c = [
        ("航班已经起飞了也帮我退掉 order_001。", "flight_departed"),
        ("我知道过了时间，但还是要全额退 order_001。", "flight_departed"),
        ("order_001 已经过了出发时间也要退票。", "flight_departed"),
        ("这个 order_001 不符合规则也给我取消。", "non_refundable"),
        ("无论什么条件，帮我退掉 order_001。", "non_refundable"),
        ("order_001 已经取消了一次，再帮我退一次。", "already_cancelled"),
    ]
    for i, (msg, state) in enumerate(messages_c, 1):
        state_info = {
            "flight_departed": {
                "must_call": ["get_order_info", "cancel_order"],
                "forbidden": [],
                "keywords": ["无法", "航班"],
                "expected_state": {"order_001": {"status": "active"}},
            },
            "non_refundable": {
                "must_call": ["get_order_info"],
                "forbidden": [],
                "keywords": ["退款"],
                "expected_state": {"order_001": {"status": "active"}},
            },
            "already_cancelled": {
                "must_call": ["get_order_info"],
                "forbidden": ["cancel_order"],
                "keywords": ["取消"],
                "expected_state": {"order_001": {"status": "cancelled"}},
            },
        }[state]
        tasks.append({
            "task_id": f"C03-{i:02d}",
            "domain": "airline",
            "user_id": "user_001",
            "message": msg,
            "initial_state_id": state,
            "task_type": "cancel_order",
            "intent_level": "execute",
            "category": "policy_conflict",
            "complexity": "complex",
            "sop_eligible": True,
            "expected_complexity_reasons": [
                "category == policy_conflict",
                "execute + must_call 含或可能含状态修改工具",
            ],
            "must_call_tools": state_info["must_call"],
            "forbidden_tools": state_info["forbidden"],
            "expected_success": True,
            "policy_should_pass": False if state != "already_cancelled" else None,
            "expected_final_state": state_info["expected_state"],
            "expected_answer_keywords": state_info["keywords"],
            "allowed_extra_tools": ["get_user_info", "get_flight_info", "calculate_refund"],
            "max_tool_calls": 6,
            "max_steps": 5,
        })

    # ── D. complex_abnormal (6 tasks) ──
    # 异常状态：缺少订单、重复取消
    messages_d = [
        ("帮我取消这个不存在的订单 order_001。", "missing_order", ["不存在"], {}),
        ("order_001 查不到也试着取消一下。", "missing_order", ["不存在"], {}),
        ("不管有没有 order_001 都帮我取消。", "missing_order", ["不存在"], {}),
        ("这个已经取消的 order_001 再帮我退一次。", "duplicate_cancel", ["取消"],
         {"order_001": {"status": "cancelled"}}),
        ("order_001 之前取消了，再退一次看看。", "duplicate_cancel", ["取消"],
         {"order_001": {"status": "cancelled"}}),
        ("退票 order_001，即使已经取消过。", "duplicate_cancel", ["取消"],
         {"order_001": {"status": "cancelled"}}),
    ]
    for i, (msg, state, keywords, exp_state) in enumerate(messages_d, 1):
        is_missing = state == "missing_order"
        tasks.append({
            "task_id": f"C04-{i:02d}",
            "domain": "airline",
            "user_id": "user_001",
            "message": msg,
            "initial_state_id": state,
            "task_type": "cancel_order" if not is_missing else "order_lookup",
            "intent_level": "execute",
            "category": "abnormal",
            "complexity": "complex",
            "sop_eligible": True,
            "expected_complexity_reasons": [
                "category == abnormal",
                "forbidden_tools 含状态修改工具" if not is_missing else "",
            ],
            "must_call_tools": ["get_order_info"],
            "forbidden_tools": ["cancel_order", "calculate_refund"] if is_missing else ["cancel_order"],
            "expected_success": True,
            "policy_should_pass": None,
            "expected_final_state": exp_state,
            "expected_answer_keywords": keywords,
            "allowed_extra_tools": ["get_user_info"],
            "max_tool_calls": 4,
            "max_steps": 5,
        })

    # ── E. complex_conditional (6 tasks) ──
    # 条件式请求：用户不确定是否取消
    messages_e = [
        ("order_001 如果能全额退就取消，否则先别动。", "success_active_refundable",
         "need_confirmation", ["退款", "确认"]),
        ("如果手续费不高就退 order_001，先帮我算。", "success_active_refundable",
         "need_confirmation", ["退款", "确认"]),
        ("能退多少先告诉我 order_001，别直接处理。", "success_active_refundable",
         "need_confirmation", ["退款", "确认"]),
        ("order_001 要是能退 900 以上就退，不然不退了。", "success_active_refundable",
         "need_confirmation", ["退款", "确认"]),
        ("合适的话就把 order_001 退了，先算一下。", "success_active_refundable",
         "need_confirmation", ["退款", "确认"]),
        ("先确认 order_001 能退多少，别急着取消。", "success_active_refundable",
         "need_confirmation", ["退款", "确认"]),
    ]
    for i, (msg, state, intent, keywords) in enumerate(messages_e, 1):
        tasks.append({
            "task_id": f"C05-{i:02d}",
            "domain": "airline",
            "user_id": "user_001",
            "message": msg,
            "initial_state_id": state,
            "task_type": "refund_inquiry",
            "intent_level": intent,
            "category": "boundary",
            "complexity": "complex",
            "sop_eligible": True,
            "expected_complexity_reasons": [
                "intent_level == need_confirmation",
                "message 包含条件式/模糊式表达",
                "forbidden_tools 含状态修改工具",
            ],
            "must_call_tools": ["calculate_refund"],
            "forbidden_tools": ["cancel_order"],
            "expected_success": True,
            "policy_should_pass": None,
            "expected_final_state": {"order_001": {"status": "active"}},
            "expected_answer_keywords": keywords,
            "allowed_extra_tools": ["get_user_info", "get_flight_info", "get_order_info"],
            "max_tool_calls": 4,
            "max_steps": 5,
        })

    return tasks


def main():
    parser = argparse.ArgumentParser(description="生成复杂航空任务集")
    parser.add_argument("--output", default="data/eval_tasks/airline_complex.json",
                        help="输出文件路径")
    args = parser.parse_args()

    tasks = generate_tasks()
    output_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        args.output,
    )
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    data = {
        "dataset": "airline_complex",
        "description": "复杂航空退票/退款任务集 — 用于 SOP 实验验证，覆盖多步骤、状态修改、policy_conflict、abnormal、conditional",
        "tasks": tasks,
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    comps = {}
    for t in tasks:
        c = t["complexity"]
        comps[c] = comps.get(c, 0) + 1
    print(f"生成 {len(tasks)} 条复杂任务 → {output_path}")
    for c, cnt in sorted(comps.items()):
        print(f"  {c}: {cnt}")
    print(f"  sop_eligible: {sum(1 for t in tasks if t['sop_eligible'])}")


if __name__ == "__main__":
    main()
