"""Unit tests for intent_router.py — route_intent classification."""

import pytest
from app.agent.intent_router import route_intent


def _make_norm(**overrides):
    """Build a minimal normalized dict for testing route_intent."""
    base = {
        "raw_text": "",
        "clean_text": "",
        "detected_domain": "unknown",
        "action_type": "unknown",
        "intent_level_hint": "query_only",
        "explicit_order_id": None,
        "normalized_order_id": None,
        "target_seat": None,
        "is_confirmation": False,
        "is_execution_request": False,
        "is_fee_question": False,
        "is_policy_question": False,
        "is_complex_multi_goal": False,
        "execution_forbidden": False,
        "is_pure_confirmation": False,
        "is_followup": False,
        "is_smalltalk": False,
        "capability_required": None,
        "capability_supported": True,
        "is_upgrade_execution": False,
        "target_cabin": None,
        "is_order_context_switch": False,
    }
    base.update(overrides)
    return base


def _make_session(**overrides):
    s = {"last_order_id": None, "last_workflow": None, "last_topic": None, "turn": 1}
    s.update(overrides)
    return s


def _make_mem(**overrides):
    m = {"recent_order_id": None, "recent_workflow": None}
    m.update(overrides)
    return m


class TestGreetingSmalltalk:
    def test_ni_hao(self):
        n = _make_norm(raw_text="你好", action_type="smalltalk", is_smalltalk=True)
        r = route_intent(n, _make_session(), _make_mem())
        assert r["route"] in ("general_chat", "clarification", "smalltalk")

    def test_capability_query(self):
        n = _make_norm(raw_text="你能做什么", action_type="smalltalk", is_smalltalk=True)
        r = route_intent(n, _make_session(), _make_mem())
        assert r["route"] in ("general_chat", "clarification", "smalltalk")


class TestRefundRouting:
    def test_refund_without_order_clarifies(self):
        n = _make_norm(raw_text="退票", action_type="possibility_inquiry",
                       detected_domain="refund")
        r = route_intent(n, _make_session(), _make_mem())
        assert r["route"] in ("clarification", "scenario_agent", "knowledge_policy")

    def test_refund_execution_with_order(self):
        n = _make_norm(raw_text="帮我取消 order_001", action_type="refund_request",
                       explicit_order_id="order_001", normalized_order_id="order_001",
                       is_execution_request=True, intent_level_hint="execute")
        r = route_intent(n, _make_session(), _make_mem())
        assert r["route"] in ("action_prepare", "scenario_agent", "business_tool")

    def test_refund_query_only(self):
        n = _make_norm(raw_text="order_001 退票能退多少钱",
                       explicit_order_id="order_001",
                       is_fee_question=True, is_execution_request=False,
                       action_type="fee_inquiry")
        r = route_intent(n, _make_session(), _make_mem())
        assert r["route"] in ("knowledge_policy", "scenario_agent", "simple_rule")

    def test_execution_forbidden(self):
        n = _make_norm(raw_text="先别退 order_001",
                       explicit_order_id="order_001",
                       execution_forbidden=True, is_execution_request=False)
        r = route_intent(n, _make_session(), _make_mem())
        assert r["route"] not in ("pending_action",)
        assert r.get("force_intent_level") in (None, "query_only")


class TestSeatRouting:
    def test_seat_execution(self):
        n = _make_norm(raw_text="帮我把 order_001 换到 14A",
                       explicit_order_id="order_001", target_seat="14A",
                       is_execution_request=True, intent_level_hint="execute",
                       detected_domain="seat")
        r = route_intent(n, _make_session(), _make_mem())
        assert r["route"] in ("action_prepare", "scenario_agent", "business_tool")


class TestPureConfirmation:
    def test_confirm_with_pending(self):
        n = _make_norm(raw_text="确认", is_pure_confirmation=True, is_confirmation=True,
                       intent_level_hint="execute")
        s = _make_session()
        s["pending_action"] = {"action": "change_seat", "order_id": "order_001"}
        r = route_intent(n, s, _make_mem())
        assert r["route"] in ("pending_action", "clarification")

    def test_confirm_without_pending(self):
        n = _make_norm(raw_text="确认", is_pure_confirmation=True,
                       intent_level_hint="query_only")
        r = route_intent(n, _make_session(), _make_mem())
        assert r["route"] in ("clarification",)


class TestInvalidOrder:
    def test_invalid_order_no_fallback(self):
        n = _make_norm(raw_text="order_999 有餐食吗",
                       explicit_order_id="order_999", normalized_order_id="order_999")
        r = route_intent(n, _make_session(), _make_mem())
        # Should not silently route to order_001
        assert r.get("switch_target_order_id") != "order_001"
