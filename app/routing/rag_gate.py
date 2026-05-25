"""RAG Gate — safety-gated router that decides whether to call offline RAG.

V1: Only explicit flight_no knowledge queries pass the gate.
All order_id, pronoun, write, confirmation, and pending cases are denied.
"""

import json
import re
from pathlib import Path
from app.core.config import settings

# Flight number pattern: MU201, CZ3102, CA1201, etc.
_FLIGHT_NO_PATTERN = re.compile(
    r'(?:MU|CZ|CA|HU|FM|ZH|HO|3U|GS|MF|SC)\d{3,4}',
    re.IGNORECASE,
)

# Order ID pattern
_ORDER_ID_PATTERN = re.compile(r'order_\w+', re.IGNORECASE)

# Pure confirmation keywords
_PURE_CONFIRM = ["确认", "确定"]

# Pronoun/demonstrative keywords that indicate missing explicit context
_PRONOUN_KW = [
    "这趟航班", "这个航班", "该航班", "这趟", "这趟飞机",
    "这个飞机", "它", "这个", "那张票", "我那票",
]

# Cached set of flight_nos that exist in the offline RAG index
_RAG_FLIGHT_NOS: set[str] | None = None


def _load_rag_flight_nos() -> set[str]:
    """Load the set of flight_nos from the RAG index. Cached after first call."""
    global _RAG_FLIGHT_NOS
    if _RAG_FLIGHT_NOS is not None:
        return _RAG_FLIGHT_NOS
    try:
        index_path = Path(__file__).parent.parent.parent / "data" / "rag_index" / "flight_chunks.json"
        if index_path.exists():
            with open(index_path, "r", encoding="utf-8") as f:
                chunks = json.load(f)
            _RAG_FLIGHT_NOS = {c.get("flight_no", "").upper() for c in chunks if c.get("flight_no")}
        else:
            _RAG_FLIGHT_NOS = set()
    except Exception:
        _RAG_FLIGHT_NOS = set()
    return _RAG_FLIGHT_NOS


def _flight_no_in_rag_index(flight_no: str | None) -> bool:
    """Check whether a flight_no exists in the offline RAG index."""
    if not flight_no:
        return False
    return flight_no.upper() in _load_rag_flight_nos()


def should_route_to_rag(
    message: str,
    shadow_decision: dict | None = None,
    normalized_input: dict | None = None,
    session_summary: dict | None = None,
) -> dict:
    """Decide whether /chat should call offline RAG for this message.

    Returns a gate decision dict with all checks enumerated.
    """
    s = session_summary or {}
    ni = normalized_input or {}

    # ── Gate checks ──────────────────────────────────────────────────
    checks = {
        "enabled": settings.RAG_GATED_INTEGRATION_ENABLED,
        "shadow_route_is_rag": False,
        "workflow_is_rag": False,
        "confidence_ok": False,
        "has_explicit_flight_no": False,
        "no_order_id": False,
        "not_write_action": False,
        "not_confirmation": False,
        "no_pending_action": False,
        "no_pronoun_reference": False,
        "flight_no_exists_in_rag_index": False,
    }

    # Check 1: config flag
    if not checks["enabled"]:
        return {
            "allowed": False,
            "reason": "RAG_GATED_INTEGRATION_ENABLED=false",
            "gate_checks": checks,
            "target_flight_no": None,
        }

    # Check 2-4: shadow decision
    sd = shadow_decision or {}
    checks["shadow_route_is_rag"] = sd.get("route") == "offline_flight_rag"
    checks["workflow_is_rag"] = sd.get("workflow") == "rag"
    checks["confidence_ok"] = float(sd.get("confidence", 0)) >= 0.90

    # Check 5-6: explicit flight_no in message
    fn_match = _FLIGHT_NO_PATTERN.search(message)
    target_flight_no = fn_match.group(0).upper() if fn_match else None
    checks["has_explicit_flight_no"] = target_flight_no is not None

    # Check 7: no order_id in message
    checks["no_order_id"] = _ORDER_ID_PATTERN.search(message) is None

    # Check 8: not a write action
    checks["not_write_action"] = not bool(sd.get("is_write_action", False))

    # Check 9: not a pure confirmation
    msg_stripped = message.strip().rstrip("。！？.!?…~ ")
    is_pure_confirm = (
        msg_stripped in _PURE_CONFIRM
        or (len(msg_stripped) <= 4 and any(kw in msg_stripped for kw in _PURE_CONFIRM))
    )
    checks["not_confirmation"] = not is_pure_confirm

    # Check 10: no pending_action in session
    checks["no_pending_action"] = not bool(s.get("pending_action"))

    # Check 11: no pronoun-only reference
    has_pronoun = any(kw in message for kw in _PRONOUN_KW)
    checks["no_pronoun_reference"] = not has_pronoun

    # Check 12: flight_no must exist in offline RAG index.
    # If the flight_no is not in the RAG index, the query must be handled
    # by the existing business /chat flow (e.g. database-backed flight lookup).
    # Only flights in the RAG index (MU201-MU802) have offline knowledge chunks.
    checks["flight_no_exists_in_rag_index"] = (
        target_flight_no is not None and _flight_no_in_rag_index(target_flight_no)
    )

    # ── All checks must pass ──
    all_pass = all(checks.values())

    # Build reason
    if all_pass:
        reason = f"all gates passed for flight_no={target_flight_no}"
    else:
        failures = [k for k, v in checks.items() if not v]
        reason = f"gate denied: {', '.join(failures)}"

    return {
        "allowed": all_pass,
        "reason": reason,
        "gate_checks": checks,
        "target_flight_no": target_flight_no,
    }
