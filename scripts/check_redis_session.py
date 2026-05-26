"""Redis session store verification — write/read/delete/TTL check.

Usage:
  python scripts/check_redis_session.py

Requires USE_REDIS_SESSION=true and a running Redis server.
Does NOT start app server, does NOT run eval.
Exits 0 on success, 1 on failure.
"""

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


async def run():
    from app.core.config import settings

    if not settings.USE_REDIS_SESSION:
        print("Redis session disabled. Set USE_REDIS_SESSION=true to test.")
        print("  PowerShell: $env:USE_REDIS_SESSION=\"true\"")
        sys.exit(1)

    print(f"Redis URL: {settings.REDIS_URL}")
    print(f"Session TTL: {settings.SESSION_TTL_SECONDS}s\n")

    # ── Connect + PING ──
    try:
        import redis.asyncio as aioredis
        client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        pong = await client.ping()
        print(f"Redis PING: {pong}")
    except Exception as e:
        print(f"Redis connection FAILED: {e}")
        sys.exit(1)

    test_sid = "redis_check_session"

    # ── Build test session ──
    sample = {
        "session_id": test_sid,
        "user_id": "user_001",
        "last_order_id": "order_001",
        "last_flight_no": "MU001",
        "last_workflow": "seat",
        "last_topic": "seat",
        "turn": 1,
        "current_user_turn": 1,
        "pending_action": {
            "action": "change_seat",
            "action_name": "change_seat",
            "workflow": "seat",
            "order_id": "order_001",
            "target_seat": "14A",
            "status": "waiting_confirmation",
            "created_user_turn": 1,
            "expires_after_user_turns": 3,
            "source": "explicit_seat_change_request",
        },
        "pending_clarification": {
            "workflow": "refund_cancel",
            "missing_field": "order_id",
            "original_message": "退票",
            "created_turn": 1,
        },
        "dialogue_focus": {
            "type": "pending_confirmation",
            "workflow": "seat",
            "action": "change_seat",
            "order_id": "order_001",
        },
        "confirmation_state": "pending_action",
    }

    # ── Write ──
    key = f"session:{test_sid}"
    try:
        payload = json.dumps(sample, ensure_ascii=False, default=str)
        await client.set(key, payload, ex=settings.SESSION_TTL_SECONDS)
        print("SET: OK")
    except Exception as e:
        print(f"SET FAILED: {e}")
        sys.exit(1)

    # ── Read ──
    try:
        raw = await client.get(key)
        if not raw:
            print("GET: key not found after SET")
            sys.exit(1)
        loaded = json.loads(raw)
        print("GET: OK")
    except Exception as e:
        print(f"GET FAILED: {e}")
        sys.exit(1)

    # ── Verify fields ──
    checks = [
        ("session_id", loaded.get("session_id") == test_sid),
        ("last_order_id", loaded.get("last_order_id") == "order_001"),
        ("pending_action.action", loaded.get("pending_action", {}).get("action") == "change_seat"),
        ("pending_action.target_seat", loaded.get("pending_action", {}).get("target_seat") == "14A"),
        ("pending_action.workflow", loaded.get("pending_action", {}).get("workflow") == "seat"),
        ("pending_clarification.workflow", loaded.get("pending_clarification", {}).get("workflow") == "refund_cancel"),
        ("dialogue_focus.type", loaded.get("dialogue_focus", {}).get("type") == "pending_confirmation"),
        ("dialogue_focus.workflow", loaded.get("dialogue_focus", {}).get("workflow") == "seat"),
        ("turn", loaded.get("turn") == 1),
        ("current_user_turn", loaded.get("current_user_turn") == 1),
    ]
    all_ok = True
    for name, ok in checks:
        status = "OK" if ok else "MISMATCH"
        if not ok:
            all_ok = False
        print(f"  {name}: {status}")
    if not all_ok:
        print("FIELD VERIFY: FAILED")
        sys.exit(1)
    print("FIELD VERIFY: OK")

    # ── TTL ──
    try:
        t = await client.ttl(key)
        print(f"TTL: {t}s (expecting > 0, < {settings.SESSION_TTL_SECONDS})")
        if t <= 0 or t > settings.SESSION_TTL_SECONDS:
            print(f"TTL unexpected: {t}")
            sys.exit(1)
    except Exception as e:
        print(f"TTL check FAILED: {e}")
        sys.exit(1)

    # ── Cleanup ──
    try:
        await client.delete(key)
        print("DELETE: OK")
    except Exception as e:
        print(f"DELETE FAILED: {e}")

    await client.aclose()
    print("\nRedis session check: PASSED")
    sys.exit(0)


if __name__ == "__main__":
    asyncio.run(run())
