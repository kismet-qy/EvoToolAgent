"""Unit tests for session_state.py core functions."""

import pytest
from app.agent.session_state import (
    create_pending_action, normalize_pending_action,
    is_pending_expired, has_valid_pending_action,
    set_pending_action, clear_pending_action,
    set_pending_action_with_focus,
)


class TestCreatePendingAction:
    def test_creates_canonical_fields(self):
        p = create_pending_action(
            action="change_seat", workflow="seat",
            order_id="order_001", current_turn=3,
            source="test", target_seat="14A",
        )
        assert p["action"] == "change_seat"
        assert p["action_name"] == "change_seat"
        assert p["workflow"] == "seat"
        assert p["order_id"] == "order_001"
        assert p["status"] == "waiting_confirmation"
        assert p["created_user_turn"] == 3
        assert p["expires_after_user_turns"] == 3  # default
        assert p["source"] == "test"
        assert p["target_seat"] == "14A"

    def test_workflow_inferred_from_action(self):
        p = create_pending_action(action="cancel_order", order_id="order_001", current_turn=1)
        assert p["workflow"] == "refund_cancel"

    def test_custom_expires(self):
        p = create_pending_action(action="cancel_order", order_id="order_001",
                                  current_turn=1, expires_after_user_turns=5)
        assert p["expires_after_user_turns"] == 5


class TestNormalizePendingAction:
    def test_normalizes_legacy_fields(self):
        legacy = {"action": "cancel_order", "created_turn": 5, "expires_after_turns": 2}
        p = normalize_pending_action(legacy)
        assert p["created_user_turn"] == 5
        assert p["expires_after_user_turns"] == 2
        assert p["action_name"] == "cancel_order"
        assert p["workflow"] == "refund_cancel"
        assert p["status"] == "waiting_confirmation"

    def test_defaults_expires_if_missing(self):
        p = normalize_pending_action({"action": "change_seat", "created_user_turn": 2})
        assert p["expires_after_user_turns"] == 3


class TestIsPendingExpired:
    def test_not_expired(self):
        p = create_pending_action(action="change_seat", current_turn=1,
                                  expires_after_user_turns=3)
        assert not is_pending_expired(p, 3)  # 3-1=2 <= 3

    def test_expired(self):
        p = create_pending_action(action="change_seat", current_turn=1,
                                  expires_after_user_turns=3)
        assert is_pending_expired(p, 5)  # 5-1=4 > 3

    def test_boundary(self):
        p = create_pending_action(action="change_seat", current_turn=1,
                                  expires_after_user_turns=3)
        assert is_pending_expired(p, 5)   # expired
        assert not is_pending_expired(p, 4)  # exactly at boundary


class TestSetClearPending:
    def test_set_and_clear_preserves_key(self, empty_session):
        set_pending_action(empty_session, {"action": "cancel_order", "status": "waiting_confirmation"})
        assert empty_session["pending_action"] is not None
        old = clear_pending_action(empty_session)
        assert old is not None
        # V3.3 regression: key must still exist (no KeyError in _session_summary)
        assert "pending_action" in empty_session
        assert empty_session["pending_action"] is None

    def test_set_pending_action_with_focus(self, empty_session):
        p = create_pending_action(action="change_seat", workflow="seat",
                                  order_id="order_001", current_turn=2)
        set_pending_action_with_focus(empty_session, p)
        assert empty_session["pending_action"] is not None
        assert empty_session["dialogue_focus"] is not None
        assert empty_session["dialogue_focus"]["type"] == "pending_confirmation"
        assert empty_session["dialogue_focus"]["workflow"] == "seat"


class TestHasValidPendingAction:
    def test_valid(self, empty_session):
        p = create_pending_action(action="change_seat", current_turn=1,
                                  expires_after_user_turns=3)
        set_pending_action(empty_session, p)
        assert has_valid_pending_action(empty_session, 3)

    def test_expired_not_valid(self, empty_session):
        p = create_pending_action(action="change_seat", current_turn=1,
                                  expires_after_user_turns=3)
        set_pending_action(empty_session, p)
        assert not has_valid_pending_action(empty_session, 5)

    def test_no_pending(self, empty_session):
        assert not has_valid_pending_action(empty_session, 1)
