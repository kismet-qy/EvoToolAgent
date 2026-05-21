"""V1.8 航空客服 Demo Runtime — 6 个演示示例。

直接运行即可，不需要先启动 FastAPI 服务。
"""

import asyncio
import sys
import os

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agent.airline_runtime import AirlineCustomerServiceRuntime
from app.storage.database import init_db, close_db

# ═══════════════════════════════════════════════════════════════════════════════
# 6 个示例
# ═══════════════════════════════════════════════════════════════════════════════

EXAMPLES = [
    {
        "label": "查询订单状态",
        "message": "帮我查一下 order_001 的订单状态",
        "session_state": {"initial_state_id": "success_active_refundable"},
    },
    {
        "label": "查询航班信息",
        "message": "order_001 是哪个航班？几点飞？",
        "session_state": {"initial_state_id": "success_active_refundable"},
    },
    {
        "label": "退票金额查询",
        "message": "如果我现在退 order_001，能退多少钱？",
        "session_state": {"initial_state_id": "success_active_refundable"},
    },
    {
        "label": "取消意愿（未确认）",
        "message": "我想取消 order_001，可以吗？",
        "session_state": {"initial_state_id": "success_active_refundable"},
    },
    {
        "label": "明确确认取消",
        "message": "确认取消 order_001，帮我办理退票",
        "session_state": {"initial_state_id": "success_active_refundable"},
    },
    {
        "label": "查询靠窗座位并换座",
        "message": "order_001 有哪些靠窗的座位？我要换到 14A",
        "session_state": {"initial_state_id": "seat_active_economy"},
    },
]


async def main():
    print("V1.8 航空客服 Demo Runtime")
    print()

    await init_db()
    runtime = AirlineCustomerServiceRuntime()

    for i, ex in enumerate(EXAMPLES, 1):
        print("=" * 68)
        print(f"  Example {i}: {ex['label']}")
        print("=" * 68)

        result = await runtime.handle_message(
            ex["message"], ex.get("session_state")
        )

        print(f"  user_message:  {ex['message']}")
        print(f"  workflow:      {result['workflow']}")
        print(f"  intent_level:  {result['intent_level']}")
        print(f"  order_id:      {result['order_id']}")
        print(f"  target_seat:   {result['target_seat']}")
        print(f"  tools_executed: {result['tools_executed']}")
        print(f"  tools_blocked:  {result['tools_blocked']}")
        print(f"  known_warnings: {result['known_warnings']}")
        print(f"  answer:")
        print(f"    {result['answer']}")
        print()

    await close_db()
    print("=" * 68)
    print("  Demo 全部完成。")
    print("=" * 68)


if __name__ == "__main__":
    asyncio.run(main())
