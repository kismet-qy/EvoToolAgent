"""Policy Retriever — 从本地 md 文件中检索相关政策。"""

import os

_POLICIES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "policies")

_POLICY_FILES = {
    "refund_policy": os.path.join(_POLICIES_DIR, "refund_policy.md"),
    "seat_policy": os.path.join(_POLICIES_DIR, "seat_policy.md"),
}

# 关键词 → 策略映射
_REFUND_KW = ["退款", "退票", "取消", "退", "不想要了", "撤销"]
_SEAT_KW = ["座", "seat", "靠窗", "过道", "中间", "出口排", "换座", "换到", "窗边", "window", "aisle", "exit"]


def _load_policy(name: str) -> str:
    path = _POLICY_FILES.get(name)
    if not path or not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


def retrieve_policies(message: str, scenario: str = "", workflow: str = "") -> list[dict]:
    """根据消息和场景检索相关策略文档。返回 [{name, title, content}]。"""
    results: list[dict] = []
    msg = message.lower()

    # refund / cancel 场景
    if any(kw in msg for kw in _REFUND_KW) or workflow == "refund_cancel" or "refund" in scenario.lower():
        content = _load_policy("refund_policy")
        if content:
            results.append({"name": "refund_policy", "title": "退票 / 退款政策", "content": content})

    # seat 场景
    if any(kw in msg for kw in _SEAT_KW) or workflow == "seat" or "seat" in scenario.lower():
        content = _load_policy("seat_policy")
        if content:
            results.append({"name": "seat_policy", "title": "座位选择 / 换座政策", "content": content})

    return results


def get_policy_summary(policies: list[dict]) -> str:
    """将策略列表浓缩为 LLM 可用的简短摘要。"""
    if not policies:
        return "无相关策略信息。"
    parts = []
    for p in policies:
        parts.append(f"【{p['title']}】\n{p['content']}")
    return "\n\n".join(parts)
