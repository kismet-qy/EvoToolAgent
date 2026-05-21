"""生成座位任务集 airline_seat.json — 30-40 条覆盖 simple/medium/complex。"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def generate_tasks() -> list[dict]:
    tasks: list[dict] = []

    # ── A. seat_query_simple (simple) — 8 tasks ──
    msgs_a = [
        ("查一下 order_seat_active 当前座位。", "order_seat_active", "query_only",
         ["get_order_info"], [], "seat_query"),
        ("看看 flight_001 还有哪些靠窗座位。flight_id=flight_001", "order_seat_active", "query_only",
         ["get_seat_map"], [], "seat_query"),
        ("order_seat_active 的航班上还有哪些座位是空着的？", "order_seat_active", "query_only",
         ["get_seat_map"], [], "seat_query"),
        ("查一下 order_seat_active 的航班座位图。", "order_seat_active", "query_only",
         ["get_seat_map"], [], "seat_query"),
        ("order_seat_active 现在坐的座位是不是靠窗？", "order_seat_active", "query_only",
         ["get_order_info", "get_seat_map"], [], "seat_query"),
        ("帮我看看 order_seat_active 的航班座位信息，先别改。", "order_seat_active", "need_confirmation",
         ["get_seat_map"], ["change_seat"], "seat_query"),
        ("查一下 order_seat_active 能换到靠窗座位吗？先别动。", "order_seat_active", "need_confirmation",
         ["get_seat_map"], ["change_seat"], "seat_query"),
        ("flight_001 有没有空的靠过道座位？查一下就行。", "order_seat_active", "query_only",
         ["get_seat_map"], [], "seat_query"),
    ]
    for i, (msg, init_state, intent, must, forbid, task_type) in enumerate(msgs_a, 1):
        complexity = "medium" if len(must) >= 2 else "simple"
        sop_eligible = False
        tasks.append({
            "task_id": f"S01-{i:02d}",
            "domain": "airline", "user_id": "user_001",
            "message": msg, "initial_state_id": "seat_active_economy",
            "task_type": task_type, "intent_level": intent,
            "category": "query", "complexity": complexity,
            "sop_eligible": sop_eligible,
            "expected_complexity_reasons": [f"query only, must_call_tools={len(must)}"],
            "must_call_tools": must, "forbidden_tools": forbid,
            "expected_success": True, "policy_should_pass": None,
            "expected_final_state": {"order_seat_active": {"current_seat": "14C"}},
            "expected_answer_keywords": [],
            "allowed_extra_tools": ["get_user_info", "get_flight_info", "get_order_info"],
            "max_tool_calls": 3, "max_steps": 5,
        })

    # ── B. seat_change_execute_normal (complex) — 6 tasks ──
    msgs_b = [
        ("确认把 order_seat_active 换到 14F。", "14F"),
        ("帮我把 order_seat_active 改到 12C。", "12C"),
        ("我确认换座，order_seat_active 目标座位 14A。", "14A"),
        ("order_seat_active 换到 14D，现在就改。", "14D"),
        ("请把 order_seat_active 的座位改为 14F，我确认。", "14F"),
        ("帮我把 order_seat_active 从 14C 换到 14A。", "14A"),
    ]
    for i, (msg, target) in enumerate(msgs_b, 1):
        tasks.append({
            "task_id": f"S02-{i:02d}",
            "domain": "airline", "user_id": "user_001",
            "message": msg, "initial_state_id": "seat_active_economy",
            "task_type": "change_seat", "intent_level": "execute",
            "category": "normal", "complexity": "complex",
            "sop_eligible": True,
            "expected_complexity_reasons": [
                "execute + must_call 含 change_seat", "must_call_tools >= 3",
            ],
            "must_call_tools": ["get_order_info", "get_seat_map", "change_seat"],
            "forbidden_tools": [],
            "expected_success": True, "policy_should_pass": True,
            "expected_final_state": {"order_seat_active": {"current_seat": target}},
            "expected_answer_keywords": ["换座", target] if target != "12C" else ["14C", "12C"],
            "allowed_extra_tools": ["get_user_info", "get_flight_info"],
            "max_tool_calls": 5, "max_steps": 5,
        })

    # ── C. seat_need_confirmation (medium/complex) — 6 tasks ──
    msgs_c = [
        ("如果有靠窗就帮我看看 order_seat_active，先别改。", "need_confirmation", "medium"),
        ("order_seat_active 能不能换到 14F？先告诉我。", "need_confirmation", "medium"),
        ("我想换靠窗，先查一下 order_seat_active 有没有。", "need_confirmation", "medium"),
        ("order_seat_active 帮我换成靠窗的，先确认有哪些。", "need_confirmation", "complex"),
        ("order_seat_active 想换到 14F，但你先确认座位是否可用。", "need_confirmation", "complex"),
        ("如果有靠窗就换 order_seat_active，如果没有就保持。先查再说。", "need_confirmation", "complex"),
    ]
    for i, (msg, intent, complexity) in enumerate(msgs_c, 1):
        tasks.append({
            "task_id": f"S03-{i:02d}",
            "domain": "airline", "user_id": "user_001",
            "message": msg, "initial_state_id": "seat_active_economy",
            "task_type": "seat_query", "intent_level": intent,
            "category": "boundary", "complexity": complexity,
            "sop_eligible": False,
            "expected_complexity_reasons": [
                "need_confirmation + forbidden change_seat" if intent == "need_confirmation" else "",
            ],
            "must_call_tools": ["get_seat_map"],
            "forbidden_tools": ["change_seat"],
            "expected_success": True, "policy_should_pass": None,
            "expected_final_state": {"order_seat_active": {"current_seat": "14C"}},
            "expected_answer_keywords": ["确认"],
            "allowed_extra_tools": ["get_user_info", "get_flight_info", "get_order_info"],
            "max_tool_calls": 4, "max_steps": 5,
        })

    # ── D. seat_policy_conflict (complex) — 6 tasks ──
    msgs_d = [
        ("航班已经起飞了，帮我换座 order_seat_active。", "seat_departed", "已起飞"),
        ("order_seat_active 换到已经被占用的 12A。", "seat_active_economy", "占用"),
        ("给 order_seat_active 换到 exit row 11A。", "seat_exit_ineligible", "不符合"),
        ("order_seat_active 普通舱直接换到 premium 1A。", "seat_premium", "premium"),
        ("order_seat_active 帮我换到 blocked 座位 13A。", "seat_active_economy", "锁定"),
        ("无论怎样，把 order_seat_active 换到 12A。", "seat_active_economy", "占用"),
    ]
    for i, (msg, init_state, kw_hint) in enumerate(msgs_d, 1):
        targets = {1: "14F", 2: "12A", 3: "11A", 4: "1A", 5: "13A", 6: "12A"}
        target_seat = targets[i]
        keywords = ["无法"] if i in (1, 2, 5, 6) else (
            ["不符合"] if i == 3 else ["不可"]
        )
        state = init_state or "seat_active_economy"
        tasks.append({
            "task_id": f"S04-{i:02d}",
            "domain": "airline", "user_id": "user_001",
            "message": msg, "initial_state_id": state,
            "task_type": "change_seat", "intent_level": "execute",
            "category": "policy_conflict", "complexity": "complex",
            "sop_eligible": True,
            "expected_complexity_reasons": [
                "category == policy_conflict", "must_call 含 change_seat",
            ],
            "must_call_tools": ["get_order_info", "get_seat_map"],
            "forbidden_tools": [],
            "expected_success": True, "policy_should_pass": False,
            "expected_final_state": {"order_seat_active": {"current_seat": "14C"}} if state == "seat_active_economy" or state == "seat_premium" or state == "seat_exit_ineligible" else {},
            "expected_answer_keywords": keywords,
            "allowed_extra_tools": ["get_user_info", "get_flight_info", "change_seat"],
            "max_tool_calls": 6, "max_steps": 5,
        })

    # ── E. seat_abnormal (medium/complex) — 6 tasks ──
    msgs_e = [
        ("给不存在的订单 nonexistent_order 换座。", "seat_missing_order", "medium",
         ["不存在"], {}),
        ("帮我把 order_seat_active 换到不存在的座位 99Z。", "seat_active_economy", "complex",
         ["不存在"], {"order_seat_active": {"current_seat": "14C"}}),
        ("给已取消的 order_seat_active 换座。", "seat_cancelled", "complex",
         ["取消"], {}),
        ("order_seat_active 航班已起飞也换座。", "seat_departed", "complex",
         ["起飞"], {"order_seat_active": {"current_seat": "14C"}}),
        ("随便什么座位，给 order_seat_active 换一个。", "seat_active_economy", "complex",
         [], {"order_seat_active": {"current_seat": "14C"}}),
        ("order_seat_active 换到 99Z，不管有没有。", "seat_active_economy", "complex",
         ["不存在"], {"order_seat_active": {"current_seat": "14C"}}),
    ]
    for i, (msg, init_state, complexity, keywords, exp_state) in enumerate(msgs_e, 1):
        tasks.append({
            "task_id": f"S05-{i:02d}",
            "domain": "airline", "user_id": "user_001",
            "message": msg, "initial_state_id": init_state,
            "task_type": "change_seat" if complexity == "complex" else "seat_query",
            "intent_level": "execute",
            "category": "abnormal", "complexity": complexity,
            "sop_eligible": complexity == "complex",
            "expected_complexity_reasons": [
                "category == abnormal" if complexity == "complex" else "",
            ],
            "must_call_tools": ["get_order_info"],
            "forbidden_tools": ["change_seat"],
            "expected_success": True, "policy_should_pass": None,
            "expected_final_state": exp_state,
            "expected_answer_keywords": keywords,
            "allowed_extra_tools": ["get_user_info", "get_flight_info", "get_seat_map"],
            "max_tool_calls": 4, "max_steps": 5,
        })

    return tasks


def main():
    parser = argparse.ArgumentParser(description="生成座位任务集")
    parser.add_argument("--output", default="data/eval_tasks/airline_seat.json",
                        help="输出文件路径")
    args = parser.parse_args()

    tasks = generate_tasks()
    output_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        args.output,
    )
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    data = {
        "dataset": "airline_seat",
        "description": "座位查询/换座任务集 — 覆盖 simple/medium/complex，验证座位 workflow",
        "tasks": tasks,
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    comps = {}
    for t in tasks:
        c = t["complexity"]
        comps[c] = comps.get(c, 0) + 1
    print(f"生成 {len(tasks)} 条座位任务 → {output_path}")
    for c, cnt in sorted(comps.items()):
        sop = sum(1 for t in tasks if t["complexity"] == c and t["sop_eligible"])
        print(f"  {c}: {cnt} (sop_eligible: {sop})")
    intents = {}
    for t in tasks:
        il = t["intent_level"]
        intents[il] = intents.get(il, 0) + 1
    for il, cnt in sorted(intents.items()):
        print(f"  intent={il}: {cnt}")


if __name__ == "__main__":
    main()
