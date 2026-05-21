"""静态校验 eval task JSON。"""
import argparse, json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.storage.seed import SEED_STATES

VALID_INTENTS = {"query_only", "need_confirmation", "execute"}
VALID_CATS = {"normal", "query", "boundary", "policy_conflict", "abnormal", "conditional"}
VALID_COMPLEXITY = {"simple", "medium", "complex"}
VALID_TOOLS = {"get_order_info", "get_flight_info", "get_user_info", "calculate_refund",
               "cancel_order", "get_seat_map", "change_seat"}
STATE_CHANGING = {"cancel_order", "change_seat"}
REQUIRED = ["task_id", "domain", "message", "initial_state_id", "task_type", "intent_level",
            "category", "must_call_tools", "forbidden_tools", "expected_final_state",
            "expected_answer_keywords"]


def validate(path: str) -> list[str]:
    errors = []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    tasks = data.get("tasks", [])
    ids = set()
    for t in tasks:
        tid = t.get("task_id", "?")
        for field in REQUIRED:
            if field not in t:
                errors.append(f"{tid}: 缺少字段 {field}")
        if tid in ids:
            errors.append(f"{tid}: 重复 task_id")
        ids.add(tid)
        if t.get("domain") != "airline":
            errors.append(f"{tid}: domain 不是 airline")
        if t.get("intent_level") not in VALID_INTENTS:
            errors.append(f"{tid}: 无效 intent_level={t.get('intent_level')}")
        if t.get("category") not in VALID_CATS:
            errors.append(f"{tid}: 无效 category={t.get('category')}")
        comp = t.get("complexity", "")
        if comp and comp not in VALID_COMPLEXITY:
            errors.append(f"{tid}: 无效 complexity={comp}")
        for tool in t.get("must_call_tools", []):
            if tool not in VALID_TOOLS:
                errors.append(f"{tid}: must_call_tools 含无效工具 {tool}")
        for tool in t.get("forbidden_tools", []):
            if tool not in VALID_TOOLS:
                errors.append(f"{tid}: forbidden_tools 含无效工具 {tool}")
        init = t.get("initial_state_id", "")
        if init and init not in SEED_STATES:
            errors.append(f"{tid}: initial_state_id={init} 不在已知 seed states 中: {list(SEED_STATES.keys())}")
        intent = t.get("intent_level", "")
        if intent in ("query_only", "need_confirmation"):
            for tool in t.get("must_call_tools", []):
                if tool in STATE_CHANGING:
                    errors.append(f"{tid}: {intent} must_call_tools 含状态修改工具 {tool}")
        if intent == "execute":
            if not t.get("expected_final_state") and t.get("must_call_tools"):
                pass  # may be acceptable for some tasks
    print(f"校验 {len(tasks)} 条任务: {len(errors)} 个错误")
    for e in errors[:20]:
        print(f"  - {e}")
    if len(errors) > 20:
        print(f"  ... 共 {len(errors)} 个错误")
    return errors


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", required=True)
    args = p.parse_args()
    validate(args.tasks)
