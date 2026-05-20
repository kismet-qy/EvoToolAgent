"""SOP Candidate 数据结构。"""
from dataclasses import dataclass, field


@dataclass
class SOPCandidate:
    sop_id: str
    domain: str
    task_type: str
    intent_level: str
    category: str
    tool_sequence: list[str] = field(default_factory=list)
    required_tools: list[str] = field(default_factory=list)
    forbidden_tools: list[str] = field(default_factory=list)
    response_obligations: list[str] = field(default_factory=list)
    preconditions: list[str] = field(default_factory=list)
    postconditions: list[str] = field(default_factory=list)
    source_task_ids: list[str] = field(default_factory=list)
    source_trace_ids: list[str] = field(default_factory=list)
    success_count: int = 0
    avg_llm_calls: float | None = None
    avg_total_tokens: float | None = None
    avg_latency_ms: float | None = None
    status: str = "candidate"
