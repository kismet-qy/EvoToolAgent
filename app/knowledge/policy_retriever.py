"""Policy Retriever — 从本地 md 文件中检索结构化策略片段。

支持 6 种策略类型：
- seat_fee_policy: 换座费用说明
- seat_change_policy: 换座条件与确认要求
- exit_row_policy: 紧急出口排资格
- refund_policy: 退款资格与金额
- cancellation_impact_policy: 取消影响
- non_refundable_ticket_policy: 不可退票说明
"""

import os
import re

_POLICIES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "policies")

_POLICY_FILES = {
    "refund_policy": os.path.join(_POLICIES_DIR, "refund_policy.md"),
    "seat_policy": os.path.join(_POLICIES_DIR, "seat_policy.md"),
}

# ── 关键词 → 策略类型映射 ──────────────────────────────────────────────────────

_REFUND_KW = ["退款", "退票", "取消", "退", "不想要了", "撤销", "不想要"]
_SEAT_KW = ["座", "seat", "靠窗", "过道", "中间", "出口排", "换座", "换到", "窗边", "window", "aisle", "exit"]
_FEE_KW = ["多少钱", "费用", "收费", "价格", "补差价", "要钱", "收费吗", "付费", "额外", "加钱"]
_EXIT_KW = ["出口排", "exit", "紧急出口", "安全出口"]
_NONREFUND_KW = ["不可退", "不退", "不能退", "non-refundable", "nonrefundable"]
_CANCEL_IMPACT_KW = ["影响", "后果", "取消后", "取消以后", "还能订", "还能买", "恢复"]


def _load_policy_text(name: str) -> str:
    path = _POLICY_FILES.get(name)
    if not path or not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


def _extract_section(text: str, start_heading: str, end_heading: str | None = None) -> str:
    """提取两个 ## 标题之间的内容。"""
    pattern = re.escape(start_heading)
    m = re.search(rf'^#{1,3}\s+{pattern}\s*$', text, re.MULTILINE)
    if not m:
        return ""
    start = m.end()
    if end_heading:
        end_pattern = re.escape(end_heading)
        end_m = re.search(rf'^#{1,3}\s+{end_pattern}\s*$', text[start:], re.MULTILINE)
        if end_m:
            return text[start:start + end_m.start()].strip()
    # 找下一个同级标题
    next_m = re.search(r'^#{1,3}\s+[^#]', text[start:], re.MULTILINE)
    if next_m:
        return text[start:start + next_m.start()].strip()
    return text[start:].strip()


def _extract_list_item(text: str, key_phrase: str) -> str:
    """提取包含关键短语的列表项或段落。"""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if key_phrase in line:
            start = max(0, i - 0)
            end = min(len(lines), i + 2)
            return "\n".join(lines[start:end]).strip()
    return ""


# ── 结构化片段抽取 ────────────────────────────────────────────────────────────

def _build_refund_snippets(full_text: str, message: str) -> list[dict]:
    snippets = []
    msg = message

    # refund_policy: 退款资格与金额
    section = _extract_section(full_text, "可退 vs 不可退票") or _extract_section(full_text, "退款金额计算") or ""
    if section:
        snippets.append({"policy_type": "refund_policy", "title": "退款资格与金额", "content": section, "source": "refund_policy.md"})

    # cancellation_impact_policy: 取消影响
    section = _extract_section(full_text, "取消影响") or ""
    if section and any(kw in msg for kw in _CANCEL_IMPACT_KW + ["取消", "退", "影响"]):
        snippets.append({"policy_type": "cancellation_impact_policy", "title": "取消影响", "content": section, "source": "refund_policy.md"})

    # non_refundable_ticket_policy: 不可退票
    if any(kw in message for kw in _NONREFUND_KW + ["能退吗", "能不能退", "还能退", "可退"]):
        section = _extract_section(full_text, "可退 vs 不可退票") or ""
        if section:
            snippets.append({"policy_type": "non_refundable_ticket_policy", "title": "可退与不可退票", "content": section, "source": "refund_policy.md"})

    # If no specific snippets extracted, fall back to relevant full sections
    if not snippets:
        # Extract the key sections
        parts = []
        for heading in ["可退 vs 不可退票", "起飞前取消", "退款金额计算", "取消影响", "确认要求", "助手可解释 vs 可执行"]:
            s = _extract_section(full_text, heading)
            if s:
                parts.append(f"## {heading}\n{s}")
        if parts:
            snippets.append({"policy_type": "refund_policy", "title": "退票退款政策", "content": "\n\n".join(parts), "source": "refund_policy.md"})

    return snippets


def _build_seat_snippets(full_text: str, message: str) -> list[dict]:
    snippets = []

    # seat_fee_policy
    if any(kw in message for kw in _FEE_KW):
        section = _extract_section(full_text, "换座费用说明") or _extract_section(full_text, "付费或受限座位") or ""
        if section:
            snippets.append({"policy_type": "seat_fee_policy", "title": "换座费用说明", "content": section, "source": "seat_policy.md"})

    # seat_change_policy
    section = _extract_section(full_text, "换座（起飞前变更）") or _extract_section(full_text, "确认要求") or ""
    if section:
        snippets.append({"policy_type": "seat_change_policy", "title": "换座条件与确认要求", "content": section, "source": "seat_policy.md"})

    # exit_row_policy
    if any(kw in message for kw in _EXIT_KW):
        section = _extract_section(full_text, "紧急出口排资格") or ""
        if section:
            snippets.append({"policy_type": "exit_row_policy", "title": "紧急出口排资格", "content": section, "source": "seat_policy.md"})

    # If no specific snippets, fall back
    if not snippets:
        parts = []
        for heading in ["座位类别", "换座（起飞前变更）", "换座费用说明", "确认要求", "助手可建议 vs 可执行"]:
            s = _extract_section(full_text, heading)
            if s:
                parts.append(f"## {heading}\n{s}")
        if parts:
            snippets.append({"policy_type": "seat_change_policy", "title": "座位选择与变更政策", "content": "\n\n".join(parts), "source": "seat_policy.md"})

    return snippets


# ── 公共 API ──────────────────────────────────────────────────────────────────

def retrieve_policies(message: str, scenario: str = "", workflow: str = "") -> list[dict]:
    """根据消息和场景检索结构化策略片段。返回 [{policy_type, title, content, source}]。"""
    results: list[dict] = []
    msg = message

    # seat domain
    if any(kw in msg for kw in _SEAT_KW) or workflow == "seat" or "seat" in scenario.lower():
        text = _load_policy_text("seat_policy")
        if text:
            results.extend(_build_seat_snippets(text, msg))

    # refund domain
    if any(kw in msg for kw in _REFUND_KW) or workflow == "refund_cancel" or "refund" in scenario.lower():
        text = _load_policy_text("refund_policy")
        if text:
            results.extend(_build_refund_snippets(text, msg))

    return results


def get_policy_summary(policies: list[dict]) -> str:
    """将策略片段列表浓缩为 LLM 可用的文本。"""
    if not policies:
        return "无相关策略信息。"
    parts = []
    for p in policies:
        parts.append(f"【{p['title']}】\n{p['content']}")
    return "\n\n---\n\n".join(parts)
