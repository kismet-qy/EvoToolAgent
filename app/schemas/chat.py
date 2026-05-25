"""Chat 相关的请求/响应模型。"""
from pydantic import BaseModel


class ChatRequest(BaseModel):
    user_id: str = "user_001"
    message: str
    session_id: str | None = None


class ChatResponse(BaseModel):
    answer: str
    session_id: str
    route: str = "scenario_agent"
    scenario: str = "general_query"
    workflow: str = "order_flight"
    intent_level: str = "query_only"
    resolved_order_id: str | None = None
    policies_used: list[str] = []
    tools_executed: list[str] = []
    tools_blocked: list[str] = []
    pending_action: dict | None = None
    write_action_executed: bool = False
    session_state_summary: dict | None = None
    needs_clarification: bool = False
    clarification_options: list[dict] | None = None
    normalized_input: dict | None = None
    intent_route: dict | None = None
    grounded_state_summary: dict | None = None
    # Memory + scratchpad (V2.0.3.1)
    memory_available: bool = False
    memory_hits_count: int = 0
    memory_used_for_routing: bool = False
    memory_used_for_order_resolution: bool = False
    memory_context: dict | None = None
    session_context_used: bool = False
    session_last_order_id: str | None = None
    session_last_workflow: str | None = None
    session_last_topic: str | None = None
    last_recommended_seat: str | None = None
    merged_context_summary: str = ""
    resolution_source: str | None = None
    mem0_provider_mode: str = "unavailable"
    mem0_raw_hits_count: int = 0
    mem0_parsed_hits_count: int = 0
    mem0_last_add_success: bool | None = None
    mem0_last_search_success: bool | None = None
    mem0_last_add_error: str = ""
    mem0_last_search_error: str = ""
    # V2.0.3.3 pending_action + verification debug
    confirmation_state: str | None = None
    pending_action_valid: bool | None = None
    pending_action_expired: bool | None = None
    post_write_verification_passed: bool | None = None
    verified_current_seat: str | None = None
    expected_target_seat: str | None = None
    # V2.0.3.3.1
    is_pure_confirmation: bool = False
    confirmation_reason: str = ""
    router_branch: str = ""
    pending_action_exists: bool = False
    session_reset_applied: bool = False
    # V2.0.4
    consistency_rewrite_applied: bool = False
    parse_error_type: str | None = None
    safe_error_response_applied: bool = False
    # V2.0.4 seat workflow
    db_reset_applied_this_turn: bool = False
    seat_workflow_stage: str = "none"
    current_user_turn: int = 0
    ambiguous_seat_reference: bool = False
    seat_change_requested: bool = False
    seat_fee_inquiry: bool = False
    session_is_new: bool = False
    session_pending_action_exists: bool = False
    _diag_received_session_id: str = ""
    _diag_actual_session_id: str = ""
    _diag_session_was_found: bool = False
    _diag_pending_from_session: bool = False
    _diag_pending_from_result: bool = False
    trace_id: str | None = None
    status: str = "ok"
    # V2.8: Shadow Router diagnostics
    shadow_router_enabled: bool = False
    shadow_route: str | None = None
    shadow_workflow: str | None = None
    shadow_confidence: float | None = None
    shadow_agreement: bool | None = None
    shadow_mismatch_type: str | None = None
    shadow_error: str | None = None
    # V2.8: Shadow Router diagnostic fields
    shadow_enabled_config_value: bool = False
    shadow_timeout_ms_config_value: int = 0
    shadow_disabled_reason: str | None = None
    shadow_call_attempted: bool = False
    # V2.8: Shadow Router backend metrics
    shadow_router_backend: str | None = None
    shadow_latency_ms: float | None = None
    # V2.8: Safety mismatch diagnosis
    shadow_real_is_write_action: bool = False
    shadow_decision_is_write_action: bool | None = None
    shadow_real_requires_confirmation: bool = False
    shadow_decision_requires_confirmation: bool | None = None
    shadow_real_pending_action_exists: bool = False
    shadow_decision_missing_fields: list[str] | None = None
    shadow_safety_reason: str | None = None
    shadow_compatibility_reason: str | None = None
    # V2.8: Gated RAG Integration diagnostics
    rag_integration_mode: str = "disabled"
    rag_gate_enabled: bool = False
    rag_gate_allowed: bool = False
    rag_gate_reason: str | None = None
    rag_gate_target_flight_no: str | None = None
    rag_sources: list[dict] | None = None
    rag_retrieved_chunk_ids: list[str] | None = None
    rag_answer_validation: dict | None = None
    # V2.10: Order-aware RAG V2 diagnostics
    order_rag_gate_allowed: bool = False
    order_rag_gate_reason: str | None = None
    order_rag_gate_order_id: str | None = None
    order_rag_gate_knowledge_focus: str | None = None
    order_rag_resolved_flight_no: str | None = None
