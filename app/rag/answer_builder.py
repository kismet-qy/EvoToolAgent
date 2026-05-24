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


# ── Chinese city name mapping ───────────────────────────────────────────────────
_CITY_CN: dict[str, str] = {
    "Shanghai": "上海", "Beijing": "北京", "Guangzhou": "广州",
    "Shenzhen": "深圳", "Chengdu": "成都", "Xian": "西安",
    "Kunming": "昆明", "Harbin": "哈尔滨",
    "Hongqiao": "虹桥", "Pudong": "浦东", "Capital": "首都",
    "Baiyun": "白云", "Baoan": "宝安", "Tianfu": "天府",
    "Xianyang": "咸阳", "Changshui": "长水", "Taiping": "太平",
}


def _cn_route(route_str: str) -> str:
    """Replace English city/airport names with Chinese where available."""
    result = route_str
    for en, cn in sorted(_CITY_CN.items(), key=lambda x: -len(x[0])):
        result = result.replace(en, cn)
    return result


def detect_rag_query_focus(query: str) -> str:
    """Detect what the user is asking about. Handles negation and multi-field.

    Returns a focus key: 'meal', 'baggage', 'aircraft', etc. or 'general'.
    For multi-field queries like "行李和餐食", returns "baggage+meal".
    """
    # ── Step 1: detect excluded fields (negation) ──
    excluded: set[str] = set()
    _negation_focus_map = {
        "餐食": "meal", "meal": "meal", "正餐": "meal",
        "行李": "baggage", "baggage": "baggage",
        "延误": "delay", "delay": "delay",
        "升舱": "upgrade", "upgrade": "upgrade",
        "退票": "refund", "refund": "refund", "退款": "refund",
        "机型": "aircraft", "aircraft": "aircraft",
        "登机口": "terminal_gate", "gate": "terminal_gate",
    }
    neg_patterns = ["别说", "不要说", "不要列", "不要列出", "不要包含", "别把", "不查"]
    for neg_kw, focus_key in _negation_focus_map.items():
        for np in neg_patterns:
            if np + neg_kw in query:
                excluded.add(focus_key)

    # ── Step 2: detect included fields ──
    scored: dict[str, int] = {}
    for focus, triggers in _FOCUS_TRIGGERS.items():
        if focus in excluded:
            continue
        score = 0
        for t in triggers:
            if re.search(t, query, re.IGNORECASE):
                score += 1
        if score > 0:
            scored[focus] = score

    if not scored:
        return "general"

    # ── Step 3: check for explicit "只告诉我 X" / "只要 X" ──
    restrict_kw = ["只告诉我", "只想知道", "只要", "只查", "就告诉我", "只告诉我"]
    for restrict in restrict_kw:
        if restrict in query:
            # Only keep the focus that matches the restricted term right after the keyword
            # e.g. "只告诉我餐食" → focus=meal
            for focus in list(scored.keys()):
                for t in _FOCUS_TRIGGERS.get(focus, []):
                    if restrict + t in query:
                        return focus

    # ── Step 4: check for explicit multi-field "X和Y" ──
    sorted_foci = sorted(scored, key=lambda k: scored[k], reverse=True)
    if len(sorted_foci) >= 2:
        top_two = sorted_foci[:2]
        # Only combine if scores are close (within 1 point)
        if abs(scored[top_two[0]] - scored[top_two[1]]) <= 1:
            return f"{top_two[0]}+{top_two[1]}"

    # Return highest-scoring single focus
    return sorted_foci[0]


def is_list_question(query: str) -> bool:
    """Check if the query is asking for a list of flights."""
    list_patterns = ["有哪些", "哪些航班", "列出", "list", "列表", "什么航班", "几个航班",
                     "which flights", "flights from", "flights to", "what flights"]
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

    route_en = fields.get("route", chunk.get("route", ""))
    route_cn = _cn_route(route_en)
    route = route_cn if route_cn != route_en else route_en

    # ── Handle multi-field focus (e.g. "baggage+meal") ──
    if "+" in focus:
        sub_foci = focus.split("+")
        parts = []
        for sf in sub_foci[:2]:
            parts.append(_focus_part(sf, fn, route, fields))
        return "；".join(parts) + suffix

    # ── Single focus ──
    body = _focus_part(focus, fn, route, fields)
    if body:
        return body + suffix

    # general fallback — concise summary with Chinese route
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


def _focus_part(focus: str, fn: str, route: str, fields: dict) -> str:
    """Build a single-focus answer fragment."""
    if focus == "meal":
        meal = fields.get("meal_service", "未找到餐食信息")
        return f"{fn}（{route}）的餐食服务：{meal}"
    if focus == "baggage":
        bag = fields.get("baggage_rule", "未找到行李信息")
        return f"{fn}（{route}）的行李规定：{bag}"
    if focus == "aircraft":
        ac = fields.get("aircraft", "未找到机型信息")
        return f"{fn}（{route}）的机型为 {ac}"
    if focus == "time":
        dep = fields.get("departure", "?")
        arr = fields.get("arrival", "?")
        return f"{fn}（{route}）计划起飞时间 {dep}，预计到达时间 {arr}"
    if focus == "terminal_gate":
        term = fields.get("terminal", "?")
        gate = fields.get("gate", "?")
        return f"{fn}（{route}）位于 {term}，登机口 {gate}"
    if focus == "cabin":
        cabins = fields.get("cabin_classes", "未找到舱位信息")
        return f"{fn}（{route}）提供以下舱位：{cabins}"
    if focus == "upgrade":
        upg = fields.get("upgrade_note", "未找到升舱信息")
        return f"{fn}（{route}）升舱信息：{upg}"
    if focus == "refund":
        ref = fields.get("refund_note", "未找到退票信息")
        return f"{fn}（{route}）退票规则：{ref}"
    if focus == "delay":
        dl = fields.get("delay_policy", "未找到延误政策信息")
        return f"{fn}（{route}）延误政策：{dl}"
    return ""


def _build_list_answer(chunks: list[dict], query: str = "") -> str:
    """Build a bullet-list answer for multi-flight queries (no markdown table)."""
    is_delay = any(kw in query for kw in ["延误风险", "容易延误", "delay risk", "likely delay"])
    header = "离线航班知识库中符合条件的航班：\n"
    if is_delay:
        header = "离线航班知识库中延误风险较高的航班：\n"
    lines = [header]

    for c in chunks[:10]:
        fields = extract_fields_from_chunk_text(c.get("text", ""))
        fn = fields.get("flight_no", c.get("flight_no", "?"))
        route_en = fields.get("route", c.get("route", "?"))
        route_cn = _cn_route(route_en) if route_en else "?"
        dep = fields.get("departure", "?")
        arr = fields.get("arrival", "?")
        ac = fields.get("aircraft", "?")
        line = f"- {fn} | {route_cn} | {dep} → {arr} | {ac}"
        if is_delay:
            dl = fields.get("delay_policy", "")
            # Extract short delay reason (first sentence or up to 40 chars)
            reason = dl.split("。")[0].split("；")[0][:50]
            # Must contain "延误" or delay-related keyword
            if "延误" in reason or "delay" in reason.lower() or "大雪" in reason or "除冰" in reason or "台风" in reason or "雷雨" in reason or "雾霾" in reason:
                line += f" — {reason}"
            else:
                line += f" — 延误风险"
        lines.append(line)
    lines.append(f"\n{DISCLAIMER}")
    return "\n".join(lines)


def _scan_all_chunks_for_list(query: str, all_chunks: list[dict]) -> list[dict]:
    """Structured scanning over ALL indexed chunks for specific list queries.

    Returns filtered chunks matching the query intent.
    """
    q = query

    # "哪些航班没有餐食" / "which flights have no meal" / "no meal"
    if any(kw in q.lower() for kw in ["没有餐食","无正餐","无餐食","不提供餐食",
                                       "no meal","no food","without meal"]):
        result = []
        for c in all_chunks:
            fields = extract_fields_from_chunk_text(c.get("text", ""))
            meal = fields.get("meal_service", "").lower()
            no_meal_sigs = ["无正餐","不提供餐食","无餐食","没有餐食",
                           "no meal","no food","without meal","仅饮品"]
            # A flight has a meal if it mentions any positive meal type
            has_positive_meal = any(kw in meal for kw in ["正餐", "简餐", "早餐", "晚餐", "点心", "粤菜", "川菜", "日式"])
            if any(sig in meal for sig in no_meal_sigs) and not has_positive_meal:
                result.append(c)
            # Also catch "无正餐服务"
            elif "无正餐" in meal:
                result.append(c)
        return result if result else chunks

    # "哪些航班是宽体机" / "wide-body"
    if any(kw in q.lower() for kw in ["宽体机","宽体","wide-body","widebody"]):
        wide_body = ["A330","B787","B777","A350","A380","B747","767","787"]
        result = []
        for c in all_chunks:
            fields = extract_fields_from_chunk_text(c.get("text", ""))
            ac = fields.get("aircraft", "")
            if any(wb in ac for wb in wide_body):
                result.append(c)
        return result if result else chunks

    # "哪些航班延误风险较高" / "delay risk"
    if any(kw in q.lower() for kw in ["延误风险","容易延误","delay risk","likely delay"]):
        delay_signals = ["大雪","低能见度","冬季","高延误","历史延误",
                        "雷雨","雾霾","除冰","台风","延误风险","容易延误"]
        scored = []
        for c in all_chunks:
            fields = extract_fields_from_chunk_text(c.get("text", ""))
            dl = fields.get("delay_policy", "")
            score = sum(1 for sig in delay_signals if sig in dl)
            if score > 0:
                c_copy = dict(c)
                c_copy["_delay_score"] = score
                scored.append(c_copy)
        scored.sort(key=lambda x: x.get("_delay_score", 0), reverse=True)
        return scored if scored else chunks

    # "哪些航班可以升舱到商务舱"
    if any(kw in q for kw in ["升舱到商务","可以升舱","升到商务舱"]):
        result = []
        for c in all_chunks:
            fields = extract_fields_from_chunk_text(c.get("text", ""))
            upg = fields.get("upgrade_note", "")
            if "商务舱" in upg and "不支持升舱" not in upg and "无商务舱" not in upg:
                result.append(c)
        return result if result else chunks

    # "flights from Shanghai to Beijing" / "Shanghai to Beijing flights"
    ql = q.lower()
    if any(p in ql for p in ["flights from", "flights to", "to flights"]):
        # Extract origin/destination from query
        origin_dest_pairs = [
            (["shanghai"],["beijing"]), (["beijing"],["shanghai"]),
        ]
        for origins, dests in origin_dest_pairs:
            if any(o in ql for o in origins) and any(d in ql for d in dests):
                result = []
                for c in all_chunks:
                    fields = extract_fields_from_chunk_text(c.get("text", ""))
                    route_str = fields.get("route", "").lower()
                    if any(o in route_str for o in origins) and any(d in route_str for d in dests):
                        result.append(c)
                if result:
                    return result
        # Generic: just return all chunks for list display
        return all_chunks[:10]

    return chunks  # fallback: use whatever retriever returned


# ── Public API ─────────────────────────────────────────────────────────────────

def build_rag_answer(query: str, chunks: list[dict]) -> dict:
    """Build a RAG answer from retrieved chunks.

    Args:
        query: Original user query.
        chunks: Retrieved chunk dicts with text, score, flight_no, etc.

    Returns:
        {"answer": str, "sources": list[dict], "retrieved_chunks": list[dict]}
    """
    def _mk_not_found():
        return {
            "answer": NOT_FOUND_ANSWER,
            "sources": [],
            "retrieved_chunks": [],
            "validation": {"passed": True, "issues": [], "quality_flags": {}},
            "reflection_applied": False,
            "reflection_reason": [],
        }

    if not chunks:
        # For list questions, try structured scanning even when retriever returns empty
        if is_list_question(query):
            try:
                import json
                from pathlib import Path as _P
                idx_path = str(_P(__file__).parent.parent.parent / "data" / "rag_index" / "flight_chunks.json")
                with open(idx_path, "r", encoding="utf-8") as _f:
                    all_chunks = json.load(_f)
                scanned = _scan_all_chunks_for_list(query, all_chunks)
                if scanned and scanned != all_chunks:
                    chunks = scanned
                else:
                    return _mk_not_found()
            except Exception:
                return _mk_not_found()
        else:
            return _mk_not_found()

    if not chunks:
        return _mk_not_found()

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
    is_list = is_list_question(query) and not dominant_fn

    if is_list:
        # Structured scanning: load all chunks for list queries
        import json
        from pathlib import Path as _Path
        idx_path = str(_Path(__file__).parent.parent.parent / "data" / "rag_index" / "flight_chunks.json")
        try:
            with open(idx_path, "r", encoding="utf-8") as _f:
                all_chunks = json.load(_f)
            scanned = _scan_all_chunks_for_list(query, all_chunks)
            if scanned:
                answer_chunks = scanned
                # Rebuild sources and retrieved_chunks from scanned results
                sources = []
                seen_ids = set()
                for c in answer_chunks:
                    cid = c.get("chunk_id", "")
                    if cid not in seen_ids:
                        seen_ids.add(cid)
                        sources.append({
                            "source_file": c.get("source_file", ""),
                            "page": c.get("page", 0),
                            "chunk_id": cid,
                            "flight_no": c.get("flight_no", ""),
                            "score": c.get("score", 0),
                        })
                retrieved_chunks = [{
                    "chunk_id": c.get("chunk_id", ""),
                    "text": c.get("text", "")[:500],
                    "page": c.get("page", 0),
                    "score": c.get("score", 0),
                } for c in answer_chunks[:20]]
        except Exception:
            pass
        answer = _build_list_answer(answer_chunks, query)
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
