"""Routing API — dry-run endpoint for LLM Router classification.

POST /routing/dry-run — classify a message without executing tools.
"""

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class RoutingRequest(BaseModel):
    message: str
    session_summary: dict | None = None


class RoutingResponse(BaseModel):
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
    missing_fields: list[str] = []


@router.post("/routing/dry-run", response_model=RoutingResponse)
async def routing_dry_run(req: RoutingRequest):
    """Classify a user message into the appropriate capability route.

    This endpoint ONLY classifies. It does not:
    - Call business tools
    - Query the RAG knowledge base
    - Modify session state
    - Create pending_action
    - Generate a user-facing answer
    """
    from app.routing.llm_router import route_message_dry_run

    decision = await route_message_dry_run(
        req.message,
        session_summary=req.session_summary,
    )
    return RoutingResponse(**decision.to_dict())
