"""Answer Builder — generate field-aware, concise RAG answers.

Follows Haystack-style pipeline separation:
  retrieval -> query focus detection -> field extraction -> focused answer.
"""

import re

NOT_FOUND_ANSWER = (
    "离线航班知识库中没有找到相关信息。该模块不提供实时航班查询。"
    "如需查询实时航班信息，请使用各航空公司官网或航旅纵横等第三方平台。"
)

DISCLAIMER = "（来源：离线模拟航班知识库，非实时数据）"

# ── Query focus triggers ───────────────────────────────────────────────────────

_FOCUS_TRIGGERS: dict[str, list[str]] = {
    "meal":  ["餐食", "餐", "吃", "饭", "meal", "food", "正餐", "简餐", "早餐", "晚餐"],
    "baggage": ["行李", "托运", "手提", "baggage", "luggage", "能带", "可以带"],
    "aircraft": ["机型", "飞机", "aircraft", "plane", "A320", "A321", "A330", "B737", "B787", "什么机型", "什么飞机"],
    "route": ["航线", "飞哪里", "到哪里", "从哪到哪", "从哪飞", "飞到哪", "route", "origin", "destination", "有哪些.*航班"],
    "time": ["起飞", "到达", "几点", "时间", "departure", "arrival", "几点飞", "什么时候飞"],
    "terminal_gate": ["航站楼", "登机口", "terminal", "gate", "T1", "T2", "T3", "B0", "B1", "B2", "C1", "C2"],
    "cabin": ["舱位", "经济舱", "商务舱", "高级经济舱", "cabin", "什么舱"],
    "upgrade": ["升舱", "升级舱位", "upgrade", "能升"],
    "refund": ["退票", "退款", "refund", "退", "取消"],
    "delay": ["延误", "晚点", "delay", "晚了", "准点", "准时"],
}


def detect_rag_query_focus(query: str) -> str:
    """Detect what the user is asking about. Returns a focus key like 'meal', 'baggage', etc.

    Falls back to 'general' when no specific focus found.
    """
    scored: dict[str, int] = {}
    for focus, triggers in _FOCUS_TRIGGERS.items():
        score = 0
        for t in triggers:
            if re.search(t, query, re.IGNORECASE):
                score += 1
        if score > 0:
            scored[focus] = score

    if not scored:
        return "general"

    # Return highest-scoring focus
    return max(scored, key=lambda k: scored[k])


def is_list_question(query: str) -> bool:
    """Check if the query is asking for a list of flights."""
    list_patterns = ["有哪些", "哪些航班", "列出", "list", "列表", "什么航班", "几个航班"]
    return any(p in query for p in list_patterns)


# ── Field extraction ───────────────────────────────────────────────────────────

# Ordered list of (key, label_pattern) for known fields.
# Order matters: earlier labels are checked first.
_KNOWN_FIELDS: list[tuple[str, str]] = [
    ("aircraft",     "Aircraft"),
    ("departure",    "Departure"),
    ("arrival",      "Arrival"),
    ("terminal",     "Terminal"),
    ("gate",         "Gate"),
    ("cabin_classes","Cabin Classes"),
    ("baggage_rule", "Baggage Rule"),
    ("meal_service", "Meal Service"),
    ("delay_policy", "Delay Policy"),
    ("upgrade_note", "Upgrade Note"),
    ("refund_note",  "Refund Note"),
]


def extract_fields_from_chunk_text(text: str) -> dict:
    """Parse structured chunk text into field dict.

    Each chunk starts with: FLIGHT_NO: Route\\nAircraft: ... | Departure: ... | Arrival: ...\\n...
    We split by known label boundaries to isolate each field's value.
    """
    fields: dict[str, str] = {}

    # Extract flight_no prefix: "MU201: rest..."
    fn_match = re.match(r'([A-Z0-9]{2,6}):\s*(.+)', text, re.DOTALL)
    if fn_match:
        fields["flight_no"] = fn_match.group(1)
        body = fn_match.group(2)
    else:
        body = text

    # Extract route from first line (ends at first newline or "Aircraft:")
    route_match = re.match(r'(.+?)\n', body)
    if route_match:
        route_line = route_match.group(1).strip()
        # Route line: "Shanghai Hongqiao -> Beijing Capital"
        if '->' in route_line:
            fields["route"] = route_line

    # Pre-split the combined "Aircraft: X | Departure: Y | Arrival: Z" line
    # by extracting the inline pipe-separated fields
    for label, key in [("Aircraft", "aircraft"), ("Departure", "departure"), ("Arrival", "arrival")]:
        m = re.search(rf'{label}:\s*([^|\n]+)', body)
        if m:
            fields[key] = m.group(1).strip()

    # For the remaining fields, find each label's position and slice between them.
    # Build a list of (start_pos, key, label) sorted by position.
    positions: list[tuple[int, str, str]] = []
    for key, label in _KNOWN_FIELDS:
        # Skip the inline fields already extracted
        if key in ("aircraft", "departure", "arrival"):
            # Only skip if already found
            if key in fields:
                continue
        m = re.search(rf'{label}:\s*', body)
        if m:
            positions.append((m.start(), key, label))

    positions.sort()

    for i, (pos, key, label) in enumerate(positions):
        val_start = pos + len(label) + 1  # skip "Label:"
        # Value ends at the next label's start, or end of text
        if i + 1 < len(positions):
            val_end = positions[i + 1][0]
        else:
            val_end = len(body)

        val = body[val_start:val_end].strip()
        val = re.sub(r'\s+', ' ', val)  # collapse whitespace
        # Strip any trailing " |" artifacts from inline fields
        val = re.sub(r'\s*\|\s*$', '', val)
        fields[key] = val

    # Extract terminal/gate from "Terminal: T2 | Gate: B16" if not already parsed
    if "terminal" not in fields:
        m = re.search(r'Terminal:\s*([^|\n]+)', body)
        if m:
            fields["terminal"] = m.group(1).strip()
    if "gate" not in fields:
        m = re.search(r'Gate:\s*([^|\n]+)', body)
        if m:
            fields["gate"] = m.group(1).strip()

    return fields


# ── Focused answer builders ─────────────────────────────────────────────────────

def _source_suffix(source_file: str, page: int, chunk_id: str) -> str:
    return f"\n\n来源：{source_file} 第 {page} 页，chunk_id={chunk_id}。"


def _build_single_focused_answer(query: str, chunk: dict, focus: str) -> str:
    """Build a focused answer for a single-flight query."""
    text = chunk.get("text", "")
    fields = extract_fields_from_chunk_text(text)
    fn = fields.get("flight_no", chunk.get("flight_no", "未知"))
    src = chunk.get("source_file", "")
    page = chunk.get("page", 0)
    cid = chunk.get("chunk_id", "")
    suffix = _source_suffix(src, page, cid)

    route = fields.get("route", chunk.get("route", ""))

    if focus == "meal":
        meal = fields.get("meal_service", "未找到餐食信息")
        return f"{fn}（{route}）的餐食服务：{meal}{suffix}"

    if focus == "baggage":
        bag = fields.get("baggage_rule", "未找到行李信息")
        return f"{fn}（{route}）的行李规定：{bag}{suffix}"

    if focus == "aircraft":
        ac = fields.get("aircraft", "未找到机型信息")
        return f"{fn}（{route}）的机型为 {ac}{suffix}"

    if focus == "time":
        dep = fields.get("departure", "?")
        arr = fields.get("arrival", "?")
        return f"{fn}（{route}）计划起飞时间 {dep}，预计到达时间 {arr}{suffix}"

    if focus == "terminal_gate":
        term = fields.get("terminal", "?")
        gate = fields.get("gate", "?")
        return f"{fn}（{route}）位于 {term}，登机口 {gate}{suffix}"

    if focus == "cabin":
        cabins = fields.get("cabin_classes", "未找到舱位信息")
        return f"{fn}（{route}）提供以下舱位：{cabins}{suffix}"

    if focus == "upgrade":
        upg = fields.get("upgrade_note", "未找到升舱信息")
        return f"{fn}（{route}）升舱信息：{upg}{suffix}"

    if focus == "refund":
        ref = fields.get("refund_note", "未找到退票信息")
        return f"{fn}（{route}）退票规则：{ref}{suffix}"

    if focus == "delay":
        dl = fields.get("delay_policy", "未找到延误政策信息")
        return f"{fn}（{route}）延误政策：{dl}{suffix}"

    # general — concise summary
    ac = fields.get("aircraft", "?")
    dep = fields.get("departure", "?")
    arr = fields.get("arrival", "?")
    term = fields.get("terminal", "")
    gate = fields.get("gate", "")
    tg = f" | {term}" if term else ""
    tg += f" 登机口 {gate}" if gate else ""
    cabins = fields.get("cabin_classes", "")
    cb = f" | 舱位：{cabins}" if cabins else ""
    return f"{fn}（{route}）：{ac}，{dep} → {arr}{tg}{cb}{suffix}"


def _build_list_answer(chunks: list[dict]) -> str:
    """Build a concise list answer for multi-flight queries."""
    lines = ["离线航班知识库中符合条件的航班：\n"]
    lines.append("| 航班 | 航线 | 起飞 | 到达 | 机型 |")
    lines.append("|------|------|------|------|------|")

    for c in chunks[:10]:
        fields = extract_fields_from_chunk_text(c.get("text", ""))
        fn = fields.get("flight_no", c.get("flight_no", "?"))
        route = fields.get("route", c.get("route", "?"))[:30]
        dep = fields.get("departure", "?")[:16]
        arr = fields.get("arrival", "?")[:16]
        ac = fields.get("aircraft", "?")
        lines.append(f"| {fn} | {route} | {dep} | {arr} | {ac} |")

    lines.append(f"\n{DISCLAIMER}")
    return "\n".join(lines)


# ── Public API ─────────────────────────────────────────────────────────────────

def build_rag_answer(query: str, chunks: list[dict]) -> dict:
    """Build a RAG answer from retrieved chunks.

    Args:
        query: Original user query.
        chunks: Retrieved chunk dicts with text, score, flight_no, etc.

    Returns:
        {"answer": str, "sources": list[dict], "retrieved_chunks": list[dict]}
    """
    if not chunks:
        return {
            "answer": NOT_FOUND_ANSWER,
            "sources": [],
            "retrieved_chunks": [],
            "validation": {"passed": True, "issues": [], "quality_flags": {}},
            "reflection_applied": False,
            "reflection_reason": [],
        }

    # Build sources list (always full)
    sources: list[dict] = []
    seen_ids: set[str] = set()
    for c in chunks:
        cid = c.get("chunk_id", "")
        if cid in seen_ids:
            continue
        seen_ids.add(cid)
        sources.append({
            "source_file": c.get("source_file", ""),
            "page": c.get("page", 0),
            "chunk_id": cid,
            "flight_no": c.get("flight_no", ""),
            "score": c.get("score", 0),
        })

    # Build retrieved_chunks list (always full)
    retrieved_chunks: list[dict] = []
    for c in chunks:
        retrieved_chunks.append({
            "chunk_id": c.get("chunk_id", ""),
            "text": c.get("text", "")[:500],
            "page": c.get("page", 0),
            "score": c.get("score", 0),
        })

    # ── Defense: exact-flight-match only ──
    dominant_fn: str | None = None
    if chunks and chunks[0].get("score", 0) >= 10:
        dominant_fn = chunks[0].get("flight_no", "")
    answer_chunks = chunks
    if dominant_fn:
        answer_chunks = [c for c in chunks if c.get("flight_no", "") == dominant_fn]

    # ── Build answer ──
    focus = detect_rag_query_focus(query)
    is_list = is_list_question(query) and not dominant_fn and len(answer_chunks) > 1

    if is_list:
        answer = _build_list_answer(answer_chunks)
    else:
        answer = _build_single_focused_answer(query, answer_chunks[0], focus)

    # ── Validate ──
    from app.rag.answer_validator import validate_rag_answer

    validation = validate_rag_answer(query, answer, answer_chunks, sources, focus=focus)

    # ── Reflect/refine if needed (deterministic, no LLM) ──
    from app.rag.answer_refiner import refine_rag_answer

    refinement = refine_rag_answer(query, answer, answer_chunks, validation, focus=focus)

    if refinement["applied"]:
        answer = refinement["answer"]
        # Re-validate after refinement
        validation = validate_rag_answer(query, answer, answer_chunks, sources, focus=focus)

    return {
        "answer": answer,
        "sources": sources,
        "retrieved_chunks": retrieved_chunks,
        "validation": validation,
        "reflection_applied": refinement["applied"],
        "reflection_reason": refinement["reasons"],
    }
