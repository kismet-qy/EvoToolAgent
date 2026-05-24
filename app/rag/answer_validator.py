"""RAG Answer Validator — lightweight quality checks on generated answers.

No LLM. No DB. Pure string/regex analysis.
"""

import re

# ── Focus → forbidden field label cross-check ──────────────────────────────────

_FOCUS_FORBIDDEN_LABELS: dict[str, list[str]] = {
    "meal":     ["Baggage Rule", "Delay Policy", "Upgrade Note", "Refund Note",
                 "Aircraft:", "Terminal:", "Gate:", "Cabin Classes:"],
    "baggage":  ["Meal Service", "Delay Policy", "Upgrade Note", "Refund Note",
                 "Aircraft:", "Terminal:", "Gate:", "Cabin Classes:"],
    "aircraft": ["Baggage Rule", "Meal Service", "Delay Policy", "Upgrade Note", "Refund Note"],
    "time":      ["Baggage Rule", "Meal Service", "Delay Policy", "Upgrade Note", "Refund Note",
                  "Aircraft:"],
    "upgrade":  ["Baggage Rule", "Meal Service", "Delay Policy", "Refund Note"],
    "refund":   ["Baggage Rule", "Meal Service", "Delay Policy", "Upgrade Note"],
    "delay":    ["Baggage Rule", "Meal Service", "Upgrade Note", "Refund Note"],
    "terminal_gate": ["Baggage Rule", "Meal Service", "Delay Policy", "Upgrade Note", "Refund Note"],
    "cabin":    ["Baggage Rule", "Meal Service", "Delay Policy", "Upgrade Note", "Refund Note"],
}


def validate_rag_answer(
    query: str,
    answer: str,
    chunks: list[dict],
    sources: list[dict],
    focus: str = "general",
) -> dict:
    """Validate a RAG answer.

    Returns:
        {"passed": bool, "issues": list[str], "quality_flags": {...}}
    """
    issues: list[str] = []
    flags: dict[str, bool] = {
        "empty_answer": False,
        "missing_source": False,
        "suspected_truncation": False,
        "broken_markdown_table": False,
        "off_focus": False,
        "unrelated_fields": False,
    }

    # 1. Empty answer
    if not answer or not answer.strip():
        flags["empty_answer"] = True
        issues.append("answer is empty")

    # 2. Missing source (only for answers that claim to have found something)
    is_not_found = "没有找到" in answer or "没有找到相关信息" in answer
    if not is_not_found and answer.strip():
        if not sources:
            flags["missing_source"] = True
            issues.append("answer has content but sources array is empty")

    # 3. Suspected truncation
    answer_stripped = answer.strip()
    # Incomplete date: "2099-1" or "2099-12-31 1" (not followed by digit or proper end)
    if re.search(r'2099-\d{1,2}$', answer_stripped):
        flags["suspected_truncation"] = True
        issues.append("answer appears truncated: ends with incomplete date")
    elif re.search(r'\d{2}:\d{2}$', answer_stripped):
        flags["suspected_truncation"] = True
        issues.append("answer appears truncated: ends with partial time")
    # Ends mid-word (Chinese character or English letter, no punctuation)
    elif re.search(r'[一-鿿]$', answer_stripped):
        # Chinese char at end without period — might be normal, only flag if short
        if len(answer_stripped) < 80:
            flags["suspected_truncation"] = True
            issues.append("answer may be truncated: short and no ending punctuation")

    # 4. Broken markdown table
    if "/------/" in answer or "/ 航班 / 航线 /" in answer:
        flags["broken_markdown_table"] = True
        issues.append("broken markdown table tokens detected: pipe characters replaced with slashes")

    # 5. Off-focus: unrelated field labels present in answer
    if focus != "general" and focus in _FOCUS_FORBIDDEN_LABELS:
        for label in _FOCUS_FORBIDDEN_LABELS[focus]:
            if label in answer:
                flags["off_focus"] = True
                issues.append(f"off_focus: '{label}' found in answer (focus={focus})")
                break

    # 6. Unrelated fields
    # If answer contains 4+ field labels from different categories, it's dumping too much
    all_labels = [
        "Aircraft", "Departure", "Arrival", "Terminal", "Gate",
        "Cabin Classes", "Baggage Rule", "Meal Service", "Delay Policy",
        "Upgrade Note", "Refund Note",
    ]
    found_labels = [lb for lb in all_labels if lb in answer]
    if len(found_labels) >= 4:
        flags["unrelated_fields"] = True
        issues.append(f"answer contains {len(found_labels)} field labels — not focused: {found_labels}")

    passed = len(issues) == 0
    return {"passed": passed, "issues": issues, "quality_flags": flags}
