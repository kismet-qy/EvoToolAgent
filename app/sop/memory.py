"""SOP Memory — 可持久化、可加载、可检索的 SOP 存储。"""
import json
from pathlib import Path
from app.sop.schema import SOPCandidate, SOPSearchQuery, SOPMatch


class SOPMemory:
    def __init__(self):
        self.candidates: dict[str, SOPCandidate] = {}

    # ── persistence ──

    @classmethod
    def load_from_json(cls, path: str) -> "SOPMemory":
        memory = cls()
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for item in data:
            sop = SOPCandidate(
                sop_id=item["sop_id"],
                domain=item.get("domain", "airline"),
                task_type=item.get("task_type", ""),
                intent_level=item.get("intent_level", "execute"),
                category=item.get("category", "unknown"),
                tool_sequence=item.get("tool_sequence", []),
                required_tools=item.get("required_tools", []),
                forbidden_tools=item.get("forbidden_tools", []),
                response_obligations=item.get("response_obligations", []),
                preconditions=item.get("preconditions", []),
                postconditions=item.get("postconditions", []),
                source_task_ids=item.get("source_task_ids", []),
                source_trace_ids=item.get("source_trace_ids", []),
                success_count=item.get("success_count", 0),
                avg_llm_calls=item.get("avg_llm_calls"),
                avg_total_tokens=item.get("avg_total_tokens"),
                avg_latency_ms=item.get("avg_latency_ms"),
                status=item.get("status", "candidate"),
            )
            memory.candidates[sop.sop_id] = sop
        return memory

    def save_to_json(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        data = []
        for sop in self.candidates.values():
            data.append({
                "sop_id": sop.sop_id,
                "domain": sop.domain,
                "task_type": sop.task_type,
                "intent_level": sop.intent_level,
                "category": sop.category,
                "tool_sequence": sop.tool_sequence,
                "required_tools": sop.required_tools,
                "forbidden_tools": sop.forbidden_tools,
                "response_obligations": sop.response_obligations,
                "preconditions": sop.preconditions,
                "postconditions": sop.postconditions,
                "source_task_ids": sop.source_task_ids,
                "source_trace_ids": sop.source_trace_ids,
                "success_count": sop.success_count,
                "avg_llm_calls": sop.avg_llm_calls,
                "avg_total_tokens": sop.avg_total_tokens,
                "avg_latency_ms": sop.avg_latency_ms,
                "status": sop.status,
            })
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    # ── mutation ──

    def add_candidates(self, candidates: list[SOPCandidate]) -> None:
        for sop in candidates:
            if sop.sop_id not in self.candidates:
                self.candidates[sop.sop_id] = sop

    def get_by_id(self, sop_id: str) -> SOPCandidate | None:
        return self.candidates.get(sop_id)

    def list_all(self) -> list[SOPCandidate]:
        return list(self.candidates.values())

    # ── retrieval ──

    def retrieve(self, query: SOPSearchQuery) -> list[SOPMatch]:
        matches: list[SOPMatch] = []

        for sop in self.candidates.values():
            score = 0.0
            reasons: list[str] = []

            # domain: required if specified
            if query.domain:
                if sop.domain != query.domain:
                    continue
                score += 2
                reasons.append(f"domain matched: {query.domain}")

            # task_type
            if query.task_type is not None:
                if sop.task_type == query.task_type:
                    score += 3
                    reasons.append(f"task_type matched: {query.task_type}")

            # intent_level
            if query.intent_level is not None:
                if sop.intent_level == query.intent_level:
                    score += 3
                    reasons.append(f"intent_level matched: {query.intent_level}")

            # category
            if query.category is not None:
                if sop.category == query.category:
                    score += 2
                    reasons.append(f"category matched: {query.category}")

            # tool_sequence
            if query.tool_sequence is not None:
                qseq = query.tool_sequence
                sseq = sop.tool_sequence
                if qseq == sseq:
                    score += 4
                    reasons.append("tool_sequence exactly matched")
                elif _is_prefix(qseq, sseq):
                    score += 2
                    reasons.append("tool_sequence prefix matched")

            if score > 0:
                matches.append(SOPMatch(sop=sop, score=score, match_reasons=reasons))

        matches.sort(key=lambda m: m.score, reverse=True)
        return matches[:query.top_k]


def _is_prefix(short: list[str], long: list[str]) -> bool:
    """检查 short 是否是 long 的前缀。"""
    if len(short) == 0 or len(short) >= len(long):
        return False
    return long[:len(short)] == short
