"""Check /chat/stream SSE endpoint — verify event types and content.

Usage:
  python scripts/check_chat_stream.py

Requires server running: uvicorn app.main:app --host 127.0.0.1 --port 8000
Tests 3 cases: general chat, seat prepare, confirmation.
"""

import json, sys
import httpx


BASE = "http://127.0.0.1:8000"

def parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    current_event = None
    for line in text.split("\n"):
        if line.startswith("event: "):
            current_event = line[7:].strip()
        elif line.startswith("data: ") and current_event:
            try:
                data = json.loads(line[6:])
            except json.JSONDecodeError:
                data = {"raw": line[6:]}
            events.append((current_event, data))
            current_event = None
    return events


def check_events(events, case_name, required, forbidden=None):
    names = {e[0] for e in events}
    missing = required - names
    bad = (forbidden or set()) & names
    ok = not missing and not bad
    status = "PASS" if ok else "FAIL"
    detail = ""
    if missing:
        detail += f" missing={missing}"
    if bad:
        detail += f" forbidden={bad}"
    print(f"  [{status}] {case_name}: events={names}{detail}")
    return ok


def main():
    passed, failed = 0, 0

    # ── Test 1: general chat ──
    print("Test 1: general chat")
    try:
        r = httpx.post(f"{BASE}/chat/stream",
                       json={"session_id": "stream_test_1", "message": "你好"},
                       timeout=30)
        events = parse_sse(r.text)
        ok = check_events(events, "general chat", {"start", "routing", "tools", "final", "done"})
        if ok: passed += 1
        else: failed += 1
    except Exception as e:
        print(f"  [FAIL] connection error: {e}")
        failed += 1

    # ── Test 2: seat prepare ──
    print("Test 2: seat prepare")
    try:
        r = httpx.post(f"{BASE}/chat/stream",
                       json={"session_id": "stream_test_2", "message": "帮我把 order_001 换到 14A"},
                       timeout=30)
        events = parse_sse(r.text)
        ok = check_events(events, "seat prepare", {"start", "routing", "pending", "tools", "final", "done"})
        # Check final.write_action_executed is false
        final_data = next((d for e, d in events if e == "final"), {})
        if final_data.get("write_action_executed") != False:
            print(f"         write_action_executed should be False")
            ok = False
        if ok: passed += 1
        else: failed += 1
    except Exception as e:
        print(f"  [FAIL] connection error: {e}")
        failed += 1

    # ── Test 3: confirmation ──
    print("Test 3: confirmation")
    try:
        r = httpx.post(f"{BASE}/chat/stream",
                       json={"session_id": "stream_test_2", "message": "确认"},
                       timeout=30)
        events = parse_sse(r.text)
        ok = check_events(events, "confirmation", {"start", "routing", "tools", "final", "done"})
        final_data = next((d for e, d in events if e == "final"), {})
        if final_data.get("write_action_executed") != True:
            print(f"         write_action_executed should be True")
            ok = False
        if ok: passed += 1
        else: failed += 1
    except Exception as e:
        print(f"  [FAIL] connection error: {e}")
        failed += 1

    total = passed + failed
    print(f"\nTotal: {total} | Passed: {passed} | Failed: {failed}")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    if "--help" in sys.argv:
        print(__doc__)
        sys.exit(0)
    main()
