"""Unit tests for extracted runtime_support helpers."""

from app.agent.runtime_support.session_summary import build_session_summary
from app.agent.runtime_support.scratchpad_helpers import (
    build_scratchpad_context, build_merged_context, build_merged_summary,
)
from app.agent.runtime_support.response_builders import build_dispatch_result


class TestSessionSummary:
    def test_all_keys_present(self):
        state = {"session_id": "s1", "user_id": "u1", "turn": 3,
                 "last_order_id": "order_001", "pending_action": None}
        s = build_session_summary(state)
        assert s["session_id"] == "s1"
        assert s["turn"] == 3
        assert s["pending_action"] is None

    def test_missing_pending_action_no_keyerror(self, empty_session):
        s = build_session_summary(empty_session)
        assert s["pending_action"] is None  # .get() default

    def test_pending_action_none(self):
        state = {"session_id": "s1", "user_id": "u1", "pending_action": None}
        s = build_session_summary(state)
        assert s["pending_action"] is None


class TestScratchpadHelpers:
    def test_build_scratchpad(self):
        session = {"last_order_id": "order_001", "last_flight_no": "MU001"}
        ctx = build_scratchpad_context(session)
        assert ctx["last_order_id"] == "order_001"
        assert ctx["last_flight_no"] == "MU001"

    def test_merged_summary(self):
        sp = {"last_order_id": "order_001", "last_workflow": "seat"}
        mem = {"recent_order_id": "order_002"}
        s = build_merged_summary(sp, mem)
        assert "order_001" in s

    def test_merged_context(self):
        sp = {"last_order_id": "order_001", "last_workflow": "seat"}
        mem = {}
        merged = build_merged_context(sp, mem)
        assert merged["_scratchpad"] is sp
        assert merged["session_last_order_id"] == "order_001"


class TestResponseBuilders:
    def test_basic_result(self):
        r = build_dispatch_result(answer="hello", workflow="order_flight")
        assert r["answer"] == "hello"
        assert r["tools_executed"] == []
        assert r["tools_blocked"] == []
        assert r["pending_action"] is None
        assert r["write_action_executed"] is False

    def test_with_pending(self):
        pending = {"action": "change_seat", "status": "waiting_confirmation"}
        r = build_dispatch_result(answer="ok", pending_action=pending, write_action_executed=False)
        assert r["pending_action"] is pending
        assert r["write_action_executed"] is False
