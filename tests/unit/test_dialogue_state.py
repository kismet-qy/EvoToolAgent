"""Unit tests for dialogue_state.py core functions."""

from app.agent.dialogue_state import (
    classify_focus_matched_action_confirmation,
    resolve_weak_confirmation,
)


class TestResolveWeakConfirmation:
    """Test weak confirmation resolution under different dialogue_focus states."""

    def test_execute_with_pending_confirmation_focus(self, session_with_pending):
        """弱确认 + pending_confirmation focus + 有效 pending → 可执行"""
        result = resolve_weak_confirmation(
            session_with_pending,
            {"confirmation_strength": "weak"},
            {},
        )
        assert result["should_execute_pending"] is True
        assert result["action"] == "execute_pending"

    def test_block_after_rag_interruption(self, session_with_pending):
        """弱确认 + non_pending_interruption focus → 不可执行"""
        session_with_pending["dialogue_focus"] = {
            "type": "non_pending_interruption",
            "route": "general_chat",
        }
        result = resolve_weak_confirmation(
            session_with_pending,
            {"confirmation_strength": "weak"},
            {},
        )
        assert result["should_execute_pending"] is False
        assert result["action"] == "ask_strong_confirmation"

    def test_block_with_rag_answered_focus(self, session_with_pending):
        """弱确认 + rag_answered focus → 不可执行"""
        session_with_pending["dialogue_focus"] = {
            "type": "rag_answered",
            "flight_no": "MU201",
        }
        result = resolve_weak_confirmation(
            session_with_pending,
            {"confirmation_strength": "weak"},
            {},
        )
        assert result["should_execute_pending"] is False
        assert result.get("rag_was_answered") is True

    def test_no_focus_ambiguous(self, session_with_pending):
        """弱确认 + 无 focus → 歧义"""
        session_with_pending["dialogue_focus"] = None
        result = resolve_weak_confirmation(
            session_with_pending,
            {"confirmation_strength": "weak"},
            {},
        )
        assert result["should_execute_pending"] is False

    def test_focus_is_pending_but_no_pending_action(self, session_with_pending):
        """focus 是 pending_confirmation 但 session 里没有 pending"""
        session_with_pending["pending_action"] = None
        result = resolve_weak_confirmation(
            session_with_pending,
            {"confirmation_strength": "weak"},
            {},
        )
        assert result["should_execute_pending"] is False


class TestClassifyFocusMatchedAction:
    """Test focus-matched action confirmation."""

    def test_refund_action_matches_refund_focus(self, session_with_refund_pending):
        """退票 + refund_cancel pending → 匹配"""
        r = classify_focus_matched_action_confirmation(
            "退票",
            session_with_refund_pending["dialogue_focus"],
            session_with_refund_pending["pending_action"],
        )
        assert r["is_focus_matched_confirmation"] is True
        assert r["workflow"] == "refund_cancel"

    def test_seat_action_matches_seat_focus(self, session_with_pending):
        """换座 + seat pending → 匹配"""
        r = classify_focus_matched_action_confirmation(
            "换座",
            session_with_pending["dialogue_focus"],
            session_with_pending["pending_action"],
        )
        assert r["is_focus_matched_confirmation"] is True
        assert r["workflow"] == "seat"

    def test_refund_action_does_not_match_seat_focus(self, session_with_pending):
        """退票 + seat pending → 不匹配"""
        r = classify_focus_matched_action_confirmation(
            "退票",
            session_with_pending["dialogue_focus"],
            session_with_pending["pending_action"],
        )
        assert r["is_focus_matched_confirmation"] is False

    def test_seat_action_does_not_match_refund_focus(self, session_with_refund_pending):
        """换座 + refund pending → 不匹配"""
        r = classify_focus_matched_action_confirmation(
            "换座",
            session_with_refund_pending["dialogue_focus"],
            session_with_refund_pending["pending_action"],
        )
        assert r["is_focus_matched_confirmation"] is False

    def test_no_focus_not_matched(self, session_with_pending):
        r = classify_focus_matched_action_confirmation(
            "退票", None, session_with_pending["pending_action"])
        assert r["is_focus_matched_confirmation"] is False

    def test_negation_blocks(self, session_with_pending):
        r = classify_focus_matched_action_confirmation(
            "不是换座", session_with_pending["dialogue_focus"],
            session_with_pending["pending_action"])
        assert r["is_focus_matched_confirmation"] is False
