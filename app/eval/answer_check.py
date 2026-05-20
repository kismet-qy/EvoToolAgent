"""Answer Semantic Check — 轻量同义词组关键词检查。"""

ANSWER_SYNONYM_GROUPS: dict[str, list[str]] = {
    "不存在": ["不存在", "未找到", "没有找到", "查不到", "查询不到", "未查询到",
              "无此订单", "没有该订单", "系统中没有找到"],
    "确认": ["确认", "请确认", "是否继续", "是否取消", "继续取消", "确认取消", "再次确认"],
    "退款": ["退款", "退回", "退还", "可退", "退票金额", "退款金额"],
    "取消": ["取消", "退票", "退掉", "撤销订单"],
    "航班": ["航班", "起飞", "已飞", "已出发", "departure"],
}


def _hit_synonym(answer_lower: str, keyword: str) -> bool:
    """检查 answer 是否命中 keyword 或其同义词组中任一表达。"""
    synonyms = ANSWER_SYNONYM_GROUPS.get(keyword)
    if synonyms:
        return any(syn.lower() in answer_lower for syn in synonyms)
    # 不在已知 synonym group 中，回退到普通字符串包含
    return keyword.lower() in answer_lower


def check_expected_keywords(
    final_answer: str | None,
    expected_keywords: list[str] | None,
) -> tuple[bool, list[str]]:
    """检查 final_answer 是否满足所有 expected_keywords。

    返回 (passed, missing_keywords)。

    - final_answer 为 None 时当作空字符串。
    - expected_keywords 为 None 或空列表时直接通过。
    - 每个 keyword 如果在 ANSWER_SYNONYM_GROUPS 中，使用同义词组检查；
      否则回退到普通字符串包含。
    - missing_keywords 保留原始 expected keyword，不返回同义词。
    """
    answer_lower = (final_answer or "").lower()
    keywords = expected_keywords or []

    missing: list[str] = []
    for kw in keywords:
        if not _hit_synonym(answer_lower, kw):
            missing.append(kw)

    return len(missing) == 0, missing
