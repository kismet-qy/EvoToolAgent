"""RAG Answer Refiner — deterministic repair of malformed answers.

V1: deterministic only (no LLM).
LLM reflection can be added later behind a config flag.
"""

from app.rag.answer_builder import extract_fields_from_chunk_text


def refine_rag_answer(
    query: str,
    answer: str,
    chunks: list[dict],
    validation: dict,
    focus: str = "general",
) -> dict:
    """Attempt to repair a malformed RAG answer.

    Returns:
        {"answer": str, "applied": bool, "reasons": list[str]}
    """
    flags = validation.get("quality_flags", {})
    reasons: list[str] = []

    # If no issues, return unchanged
    if validation.get("passed", True):
        return {"answer": answer, "applied": False, "reasons": []}

    # ── Broken table → rebuild as bullet list ──
    if flags.get("broken_markdown_table"):
        new_answer = _rebuild_list_bullets(chunks)
        if new_answer:
            reasons.append("rebuilt list answer as bullet points (broken table detected)")
            return {"answer": new_answer, "applied": True, "reasons": reasons}

    # ── Off-focus / unrelated fields → rebuild from fields ──
    if flags.get("off_focus") or flags.get("unrelated_fields"):
        if chunks:
            new_answer = _rebuild_focused_answer(chunks[0], focus)
            if new_answer:
                reasons.append(f"rebuilt focused answer for focus={focus}")
                return {"answer": new_answer, "applied": True, "reasons": reasons}

    # ── Suspected truncation → rebuild from fields ──
    if flags.get("suspected_truncation"):
        if chunks:
            new_answer = _rebuild_focused_answer(chunks[0], focus)
            if new_answer:
                reasons.append(f"rebuilt answer (suspected truncation, focus={focus})")
                return {"answer": new_answer, "applied": True, "reasons": reasons}

    # ── Missing source → append source if we can ──
    if flags.get("missing_source") and chunks:
        src = chunks[0].get("source_file", "")
        page = chunks[0].get("page", 0)
        cid = chunks[0].get("chunk_id", "")
        suffix = f"\n\n来源：{src} 第 {page} 页，chunk_id={cid}。"
        if suffix.strip() not in answer:
            reasons.append("appended missing source citation")
            return {"answer": answer.rstrip() + suffix, "applied": True, "reasons": reasons}

    return {"answer": answer, "applied": False, "reasons": []}


# ── Rebuild helpers ────────────────────────────────────────────────────────────

def _rebuild_list_bullets(chunks: list[dict]) -> str:
    """Rebuild list answer as bullet points instead of markdown table."""
    if not chunks:
        return ""

    lines = ["离线航班知识库中符合条件的航班：\n"]
    for c in chunks[:10]:
        fields = extract_fields_from_chunk_text(c.get("text", ""))
        fn = fields.get("flight_no", c.get("flight_no", "?"))
        route = fields.get("route", c.get("route", "?"))
        dep = fields.get("departure", "?")
        arr = fields.get("arrival", "?")
        ac = fields.get("aircraft", "?")
        src = c.get("source_file", "")
        page = c.get("page", 0)
        cid = c.get("chunk_id", "")
        lines.append(f"- {fn} | {route} | {dep} → {arr} | {ac}")
        lines.append(f"  来源：{src} 第 {page} 页，{cid}")

    lines.append(f"\n（来源：离线模拟航班知识库，非实时数据）")
    return "\n".join(lines)


def _rebuild_focused_answer(chunk: dict, focus: str) -> str:
    """Rebuild a focused single-flight answer from extracted fields."""
    text = chunk.get("text", "")
    fields = extract_fields_from_chunk_text(text)
    fn = fields.get("flight_no", chunk.get("flight_no", "?"))
    src = chunk.get("source_file", "")
    page = chunk.get("page", 0)
    cid = chunk.get("chunk_id", "")
    suffix = f"\n\n来源：{src} 第 {page} 页，chunk_id={cid}。"
    route = fields.get("route", chunk.get("route", ""))

    focus_handlers: dict[str, str] = {
        "meal":     f"{fn}（{route}）的餐食服务：{fields.get('meal_service', '未找到')}",
        "baggage":  f"{fn}（{route}）的行李规定：{fields.get('baggage_rule', '未找到')}",
        "aircraft": f"{fn}（{route}）的机型为 {fields.get('aircraft', '未找到')}",
        "time":     f"{fn}（{route}）计划起飞时间 {fields.get('departure', '?')}，预计到达时间 {fields.get('arrival', '?')}",
        "terminal_gate": f"{fn}（{route}）位于 {fields.get('terminal', '?')}，登机口 {fields.get('gate', '?')}",
        "cabin":    f"{fn}（{route}）提供以下舱位：{fields.get('cabin_classes', '未找到')}",
        "upgrade":  f"{fn}（{route}）升舱信息：{fields.get('upgrade_note', '未找到')}",
        "refund":   f"{fn}（{route}）退票规则：{fields.get('refund_note', '未找到')}",
        "delay":    f"{fn}（{route}）延误政策：{fields.get('delay_policy', '未找到')}",
    }

    body = focus_handlers.get(focus)
    if not body:
        # general fallback
        ac = fields.get("aircraft", "?")
        dep = fields.get("departure", "?")
        arr = fields.get("arrival", "?")
        term = fields.get("terminal", "")
        gate = fields.get("gate", "")
        tg = f" | {term}" if term else ""
        tg += f" 登机口 {gate}" if gate else ""
        body = f"{fn}（{route}）：{ac}，{dep} → {arr}{tg}"

    return f"{body}{suffix}"
