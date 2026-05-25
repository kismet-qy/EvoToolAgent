"""Router decision schema — pure dataclass, no dependencies."""

from dataclasses import dataclass, field


@dataclass
class RouterDecision:
    route: str = "general_chat"
    workflow: str = "unknown"
    confidence: float = 0.0
    reason: str = ""
    is_write_action: bool = False
    requires_confirmation: bool = False
    target_order_id: str | None = None
    target_flight_no: str | None = None
    target_cabin: str | None = None
    target_seat: str | None = None
    missing_fields: list[str] = field(default_factory=list)
    router_backend: str = "llm"
    latency_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "route": self.route,
            "workflow": self.workflow,
            "confidence": self.confidence,
            "reason": self.reason,
            "is_write_action": self.is_write_action,
            "requires_confirmation": self.requires_confirmation,
            "target_order_id": self.target_order_id,
            "target_flight_no": self.target_flight_no,
            "target_cabin": self.target_cabin,
            "target_seat": self.target_seat,
            "missing_fields": self.missing_fields,
            "router_backend": self.router_backend,
            "latency_ms": self.latency_ms,
        }
