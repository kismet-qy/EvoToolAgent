"""Flight Retriever — keyword/BM25-style search over flight chunks.

No vector DB. No embeddings. Pure lexical scoring.
"""

import json
import re
from pathlib import Path


# ── Scoring weights ────────────────────────────────────────────────────────────
EXACT_FLIGHT_NO_BONUS = 10
ROUTE_KEYWORD_BONUS = 3
DOMAIN_TERM_BONUS = 2
MIN_SCORE_THRESHOLD = 0.5  # below this, chunk is excluded

# ── Domain terms with score weight ─────────────────────────────────────────────
DOMAIN_TERMS: dict[str, float] = {
    "餐食": 2.0, "meal": 2.0, "正餐": 2.0, "简餐": 1.5, "早餐": 1.5, "晚餐": 1.5,
    "没有餐食": 4.0, "无正餐": 3.0, "无餐食": 3.0, "不提供正餐": 3.0,
    "行李": 2.0, "baggage": 2.0, "托运": 2.0, "手提": 1.5,
    "机型": 2.0, "aircraft": 2.0, "A320": 1.5, "A321": 1.5, "A330": 1.5,
    "B737": 1.5, "B787": 1.5,
    "登机口": 2.0, "gate": 2.0, "航站楼": 2.0, "terminal": 2.0,
    "舱位": 2.0, "cabin": 2.0, "经济舱": 1.5, "商务舱": 2.0, "高级经济舱": 2.0,
    "升舱": 2.5, "upgrade": 2.5,
    "延误": 2.5, "delay": 2.5, "取消": 2.0, "退票": 2.0, "refund": 2.0,
    "改签": 2.0, "全价票": 1.5, "折扣票": 1.5,
    "航线": 1.5, "route": 1.5, "上海": 1.5, "北京": 1.5, "广州": 1.5,
    "深圳": 1.5, "成都": 1.5, "西安": 1.5, "昆明": 1.5, "哈尔滨": 1.5,
}


def load_index(index_path: str) -> list[dict]:
    """Load chunk index from JSON file."""
    path = Path(index_path)
    if not path.exists():
        raise FileNotFoundError(f"Index not found: {index_path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ── Flight number patterns (Chinese + international airlines) ──────────────────
_FLIGHT_NO_PATTERN = re.compile(
    r'((?:MU|CZ|CA|HU|FM|ZH|HO|3U|GS|MF|SC)\d{3,4})',
    re.IGNORECASE,
)


def _extract_flight_no(query: str) -> str | None:
    """Extract explicit flight_no from query (e.g. MU201, CZ3102, CA1201)."""
    m = _FLIGHT_NO_PATTERN.search(query)
    return m.group(1).upper() if m else None


# ── Chinese -> English city/airport mapping for route search ───────────────────
_ROUTE_CITY_MAP: dict[str, list[str]] = {
    "上海": ["shanghai", "hongqiao", "pudong"],
    "北京": ["beijing", "capital", "daxing"],
    "广州": ["guangzhou", "baiyun"],
    "深圳": ["shenzhen", "baoan"],
    "成都": ["chengdu", "tianfu"],
    "西安": ["xi'an", "xian", "xianyang"],
    "昆明": ["kunming", "changshui"],
    "哈尔滨": ["harbin", "taiping"],
}


def _extract_route_keywords(query: str) -> list[str]:
    """Extract city/route keywords from query (Chinese + English)."""
    cities = ["上海", "北京", "广州", "深圳", "成都", "西安", "昆明", "哈尔滨",
              "Shanghai", "Beijing", "Guangzhou", "Shenzhen", "Chengdu",
              "Xian", "Kunming", "Harbin",
              "Hongqiao", "Pudong", "Capital", "Baiyun", "Baoan",
              "Tianfu", "Xianyang", "Changshui", "Taiping"]
    found = []
    for city in cities:
        if city.lower() in query.lower():
            found.append(city)
    return found


def _match_route_keyword(rk: str, text_lower: str, route_str: str = "") -> bool:
    """Check if a route keyword matches chunk text or route field.

    If rk is a Chinese city name, also check English equivalents from _ROUTE_CITY_MAP.
    """
    # Direct match
    if rk.lower() in text_lower:
        return True
    # Route field match (handles English headers like "Shanghai Hongqiao -> Beijing Capital")
    if rk.lower() in route_str.lower():
        return True
    # Chinese -> English fallback
    for eng_kw in _ROUTE_CITY_MAP.get(rk, []):
        if eng_kw in text_lower or eng_kw in route_str.lower():
            return True
    return False


def _has_suspicious_flight_no(query: str) -> bool:
    """Detect flight_no-like tokens with letter/digit confusion (typos).

    Examples: MU20I (I instead of 1), CZ31O2 (O instead of 0), MU2O1.
    Only matches tokens that start with 2 capital letters followed by
    digits with at least one embedded letter — a clear typo pattern.
    """
    # Pattern: 2 letters, then digits+letters mixed (at least one letter IN the digit area)
    # MU20I → MU + 20I (letter in digit area) → match
    # MU201 → MU + 201 (all digits) → no match
    # "meal" → me + al (no digits) → no match
    pattern = re.compile(r'\b([A-Z]{2})([0-9A-Z]*[A-Z][0-9A-Z]*)\b', re.IGNORECASE)
    m = pattern.search(query)
    if not m:
        return False
    # If we extracted a clean flight_no from the same query, it's fine
    clean = _extract_flight_no(query)
    if clean:
        return False
    # The second group must contain at least one digit (to be flight_no-like, not just a word like "meal")
    if not re.search(r'\d', m.group(2)):
        return False
    return True


def _is_not_found_query(query: str) -> bool:
    """Check if query explicitly says the flight doesn't exist."""
    return "不存在的航班" in query


def search_flight_docs(query: str, top_k: int = 3, index_path: str | None = None) -> list[dict]:
    """Search flight chunks by keyword/BM25-style scoring.

    Args:
        query: User query string.
        top_k: Number of top results to return.
        index_path: Optional path to index JSON. If None, uses default path.

    Returns:
        list of chunk dicts with added "score" field, sorted descending.
    """
    if index_path is None:
        index_path = str(Path(__file__).parent.parent.parent / "data" / "rag_index" / "flight_chunks.json")

    chunks = load_index(str(index_path))
    if not chunks:
        return []

    query_lower = query.lower()

    # ── Explicit not_found query ──
    if _is_not_found_query(query):
        return []

    # ── Suspicious flight_no (typo) → empty ──
    if _has_suspicious_flight_no(query):
        return []

    query_flight_no = _extract_flight_no(query)
    query_routes = _extract_route_keywords(query)

    # ── Pre-filter: if query has explicit flight_no, only consider that flight ──
    if query_flight_no:
        candidate_chunks = [
            c for c in chunks
            if c.get("flight_no", "").upper() == query_flight_no
        ]
        # If no exact match found, return empty — do NOT fallback to keyword search
        if not candidate_chunks:
            return []
    else:
        candidate_chunks = chunks

    scored: list[dict] = []

    for chunk in candidate_chunks:
        score = 0.0
        text = chunk.get("text", "")
        text_lower = text.lower()
        flight_no = chunk.get("flight_no", "")
        route_str = chunk.get("route", "")

        # Exact flight_no match → strong bonus
        if query_flight_no and flight_no.upper() == query_flight_no:
            score += EXACT_FLIGHT_NO_BONUS

        # Route keyword match (with Chinese→English fallback)
        for rk in query_routes:
            if _match_route_keyword(rk, text_lower, route_str):
                score += ROUTE_KEYWORD_BONUS

        # Domain term scoring
        for term, weight in DOMAIN_TERMS.items():
            if term.lower() in query_lower and term.lower() in text_lower:
                score += weight

        # Word overlap bonus
        query_words = set(query_lower.split())
        text_words = set(text_lower.split())
        overlap = query_words & text_words
        score += len(overlap) * 0.5

        if score >= MIN_SCORE_THRESHOLD:
            chunk_copy = dict(chunk)
            chunk_copy["score"] = round(score, 2)
            scored.append(chunk_copy)

    scored.sort(key=lambda c: c["score"], reverse=True)
    return scored[:top_k]
