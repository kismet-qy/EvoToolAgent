"""V2.0 真实场景 Demo — 终端演示连续对话。"""

import asyncio
import sys
import os

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agent.airline_runtime import AirlineCustomerServiceRuntime
from app.storage.database import init_db, close_db

# ═══════════════════════════════════════════════════════════════════════════════
# 场景定义
# ═══════════════════════════════════════════════════════════════════════════════

SCENARIOS = [
    {
        "name": "场景 A: 座位偏好查询与换座",
        "turns": [
            {
                "label": "A1 — 查询座位属性 + 表达偏好",
                "message": "我的座位在哪，是靠窗还是过道？如果不是靠窗，帮我看看有没有靠窗能换，别给我中间座。",
            },
            {
                "label": "A2 — 确认换座",
                "message": "那就换你推荐的那个靠窗座位。",
            },
        ],
    },
    {
        "name": "场景 B: 退票咨询与取消决策",
        "turns": [
            {
                "label": "B1 — 退票咨询",
                "message": "我这张票还能不能退？能退的话能退多少钱？取消以后有什么影响？",
            },
            {
                "label": "B2 — 决定不取消",
                "message": "那先别取消，我只是问问。",
            },
        ],
    },
    {
        "name": "场景 C: 直接换座（明确指令）",
        "turns": [
            {
                "label": "C1 — 直接要求换到14A",
                "message": "帮我把 order_001 换到 14A",
            },
        ],
    },
    {
        "name": "场景 D: 确认取消订单",
        "turns": [
            {
                "label": "D1 — 想取消但未确认",
                "message": "我想取消 order_001，能取消吗？",
            },
            {
                "label": "D2 — 明确确认",
                "message": "确认取消，帮我办理。",
            },
        ],
    },
]


async def run_scenario(runtime, scenario, session_state):
    print(f"\n{'#' * 68}")
    print(f"#  {scenario['name']}")
    print(f"{'#' * 68}")

    for turn in scenario["turns"]:
        print(f"\n  ── {turn['label']} ──")
        print(f"  user: {turn['message']}")

        result = await runtime.handle_message(turn["message"], session_state)
        session_state["session_id"] = result["session_id"]

        print(f"  scenario:       {result['scenario']}")
        print(f"  workflow:       {result['workflow']}")
        print(f"  intent_level:   {result['intent_level']}")
        print(f"  order_id:       {result['resolved_order_id']}")
        print(f"  tools_executed: {result['tools_executed']}")
        print(f"  tools_blocked:  {result['tools_blocked']}")
        print(f"  policies_used:  {result['policies_used']}")
        print(f"  pending_action: {result['pending_action']}")
        if result.get("needs_clarification"):
            print(f"  needs_clarification: True")
            print(f"  options: {result.get('clarification_options')}")
        print(f"  agent: {result['answer']}")

    return session_state


async def main():
    print("V2.0 真实场景 Demo — 航空客服")
    print()

    await init_db()
    runtime = AirlineCustomerServiceRuntime()

    for scenario in SCENARIOS:
        session_state = {
            "initial_state_id": "seat_active_economy" if "座" in scenario["name"] else "success_active_refundable",
            "user_id": "user_001",
        }
        await run_scenario(runtime, scenario, session_state)

    await close_db()

    print(f"\n{'#' * 68}")
    print("#  Demo 全部完成。")
    print(f"{'#' * 68}")


if __name__ == "__main__":
    asyncio.run(main())
