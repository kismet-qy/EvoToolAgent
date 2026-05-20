"""Demo 脚本：调用 /chat 完成取消订单流程并打印 trace。"""
import asyncio
import httpx
import json
import sys
import os

# 修复 Windows 控制台中文乱码
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE_URL = "http://127.0.0.1:8000"


async def main():
    async with httpx.AsyncClient(timeout=60.0) as client:
        # 1. Health check
        print("=" * 60)
        print("1. GET /health")
        resp = await client.get(f"{BASE_URL}/health")
        print(f"   Response: {resp.json()}")
        print()

        # 2. Manual tool test
        print("=" * 60)
        print("2. POST /tools/call (get_order_info)")
        resp = await client.post(
            f"{BASE_URL}/tools/call",
            json={"tool_name": "get_order_info", "tool_args": {"order_id": "order_001"}},
        )
        print(f"   Result: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")
        print()

        # 3. Chat request
        print("=" * 60)
        print("3. POST /chat")
        chat_request = {
            "user_id": "user_001",
            "message": "我确认取消 order_001。",
        }
        print(f"   Request: {json.dumps(chat_request, ensure_ascii=False)}")
        resp = await client.post(f"{BASE_URL}/chat", json=chat_request)
        chat_result = resp.json()
        print(f"   trace_id: {chat_result['trace_id']}")
        print(f"   status: {chat_result['status']}")
        print(f"   answer: {chat_result['answer']}")
        print()

        # 4. Query trace
        trace_id = chat_result["trace_id"]
        print("=" * 60)
        print(f"4. GET /traces/{trace_id}")
        resp = await client.get(f"{BASE_URL}/traces/{trace_id}")
        trace_data = resp.json()
        print(f"   User input: {trace_data['user_input']}")
        print(f"   Status: {trace_data['status']}")
        print(f"   Final answer: {trace_data['final_answer']}")
        print(f"   Steps: {len(trace_data['steps'])}")
        for step in trace_data["steps"]:
            print(f"   --- Step {step['step_index']} ---")
            print(f"   Tool: {step['tool_name']}")
            print(f"   Args: {json.dumps(step['tool_args'], ensure_ascii=False)}")
            print(f"   Result: {json.dumps(step['tool_result'], ensure_ascii=False, indent=4)}")
            if step.get('policy_passed') is not None:
                print(f"   Policy passed: {step['policy_passed']} ({step['policy_reason']})")
            if step.get('error_message'):
                print(f"   Error: {step['error_message']}")
            print()
        print("=" * 60)
        print("Demo completed!")


if __name__ == "__main__":
    asyncio.run(main())
