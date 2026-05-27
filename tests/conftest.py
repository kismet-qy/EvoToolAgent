"""pytest conftest — shared fixtures for unit tests."""
import pytest


@pytest.fixture
def empty_session():
    """A clean session dict with no state."""
    return {
        "session_id": "test_session",
        "user_id": "user_001",
        "last_order_id": None,
        "last_flight_id": None,
        "last_seat": None,
        "last_flight_no": None,
        "last_workflow": None,
        "last_topic": None,
        "turn": 0,
        "current_user_turn": 0,
        "pending_action": None,
        "confirmation_state": "none",
        "dialogue_focus": None,
        "pending_clarification": None,
        "expired_pending_action": None,
    }


@pytest.fixture
def session_with_pending():
    """A session dict with a seat change pending_action."""
    return {
        "session_id": "test_session",
        "user_id": "user_001",
        "last_order_id": "order_001",
        "last_flight_no": "MU001",
        "last_workflow": "seat",
        "last_topic": "seat",
        "turn": 2,
        "current_user_turn": 2,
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
        "confirmation_state": "pending_action",
        "dialogue_focus": {
            "type": "pending_confirmation",
            "workflow": "seat",
            "action": "change_seat",
            "order_id": "order_001",
            "created_turn": 1,
        },
    }


@pytest.fixture
def session_with_refund_pending():
    """A session with a cancel_order pending."""
    return {
        "session_id": "test_session",
        "user_id": "user_001",
        "last_order_id": "order_001",
        "last_workflow": "refund_cancel",
        "turn": 2,
        "current_user_turn": 2,
        "pending_action": {
            "action": "cancel_order",
            "action_name": "cancel_order",
            "workflow": "refund_cancel",
            "order_id": "order_001",
            "status": "waiting_confirmation",
            "created_user_turn": 1,
            "expires_after_user_turns": 3,
            "source": "refund_cancel_prepare",
        },
        "confirmation_state": "pending_action",
        "dialogue_focus": {
            "type": "pending_confirmation",
            "workflow": "refund_cancel",
            "action": "cancel_order",
            "order_id": "order_001",
            "created_turn": 1,
        },
    }
