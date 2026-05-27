"""Session summary helper — extracted from airline_runtime.py.

Pure function: reads session fields with defensive .get(), builds a summary dict.
Never mutates session. No KeyError when keys are missing or None.
"""


def build_session_summary(state: dict) -> dict:
    return {
        "session_id": state.get("session_id", ""),
        "user_id": state.get("user_id", ""),
        "last_order_id": state.get("last_order_id"),
        "last_flight_id": state.get("last_flight_id"),
        "last_seat": state.get("last_seat"),
        "pending_action": state.get("pending_action"),
        "last_scenario": state.get("last_scenario"),
        "last_route": state.get("last_route"),
        "last_workflow": state.get("last_workflow"),
        "last_topic": state.get("last_topic"),
        "turn": state.get("turn", 0),
    }
