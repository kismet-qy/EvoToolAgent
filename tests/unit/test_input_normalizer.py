"""Unit tests for input_normalizer.py — entity extraction and intent classification."""

import pytest
from app.agent.input_normalizer import normalize_user_input


def _run(msg, pending=None, session=None):
    s = session or {"last_order_id": None, "last_workflow": None, "last_topic": None}
    mem = {"recent_order_id": None}
    return normalize_user_input(msg, s, mem)


class TestOrderIdNormalization:
    def test_order001_to_order_001(self):
        r = _run("order001")
        assert r["normalized_order_id"] == "order_001"

    def test_order_001_unchanged(self):
        r = _run("order_001")
        assert r["explicit_order_id"] == "order_001"

    def test_order999_to_order_999(self):
        r = _run("order999")
        assert r["normalized_order_id"] == "order_999"

    def test_order_not_in_general_text(self):
        r = _run("帮我查一下 order_001 的退款")
        assert r["explicit_order_id"] == "order_001"


class TestSeatExtraction:
    def test_seat_14A_explicit(self):
        r = _run("帮我把 order_001 换到 14A")
        assert r["target_seat"] == "14A"
        assert r["seat_change_requested"] is True

    def test_seat_14D(self):
        r = _run("order_001 换到 14D")
        assert r["target_seat"] == "14D"

    def test_seat_14C(self):
        r = _run("帮我把 order_001 换到 14C")
        assert r["target_seat"] == "14C"


class TestRefundIntent:
    def test_refund_basic(self):
        r = _run("退票")
        assert r["action_type"] not in ("smalltalk", "status_query")

    def test_cancel_with_order(self):
        r = _run("帮我取消 order_001")
        assert r["explicit_order_id"] == "order_001"

    def test_refund_query_only(self):
        r = _run("order_001 退票能退多少钱")
        assert r["is_fee_question"] is True

    def test_just_asking_refund(self):
        r = _run("我只是问问 order_001 退票扣多少钱")
        assert r["execution_forbidden"] is True


class TestGreetingSmalltalk:
    @pytest.mark.parametrize("msg", [
        "你好", "您好", "谢谢", "在吗", "你能做什么",
    ])
    def test_greetings(self, msg):
        r = _run(msg)
        # Greetings must not be classified as confirmation or execution
        assert r["is_pure_confirmation"] is False
        assert r["is_execution_request"] is False


class TestUpgradeIntent:
    def test_upgrade_execution(self):
        r = _run("帮我把 order_001 升到商务舱")
        assert r["target_cabin"] == "business"

    def test_upgrade_query_price(self):
        r = _run("order_001 升到高级经济舱多少钱")
        assert r["is_fee_question"] is True

    def test_upgrade_forbidden(self):
        r = _run("不要升舱，问问价格 order_001")
        assert r["execution_forbidden"] is True


class TestRagIntent:
    def test_meal_query(self):
        r = _run("MU201 有餐食吗")
        # Should not be execution request
        assert r["is_execution_request"] is False

    def test_baggage_query(self):
        r = _run("MU201 行李能带多少")
        assert r["is_execution_request"] is False
