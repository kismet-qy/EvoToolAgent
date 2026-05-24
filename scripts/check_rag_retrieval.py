"""Direct RAG retrieval check — no server needed.

Usage:
  python scripts/check_rag_retrieval.py
  python scripts/check_rag_retrieval.py "MU201 有餐食吗"
  python scripts/check_rag_retrieval.py "有哪些上海到北京的航班"
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.rag.flight_retriever import search_flight_docs, _extract_flight_no
from app.rag.answer_builder import build_rag_answer

QUERIES = [
    "MU201 有餐食吗",
    "MU201 行李能带多少",
    "ZZ999 有什么信息",
    "有哪些上海到北京的航班",
    "MU801 延误了怎么办",
    "MU203 升舱多少钱",
    "哪些航班可以升舱到商务舱",
    "CZ3102 行李规定是什么",
]


def main():
    queries = sys.argv[1:] if len(sys.argv) > 1 else QUERIES

    for query in queries:
        flight_no = _extract_flight_no(query)
        chunks = search_flight_docs(query, top_k=5)
        result = build_rag_answer(query, chunks)

        fn_list = [c.get("flight_no", "?") for c in chunks]
        scores = [c.get("score", 0) for c in chunks]
        src_fns = sorted({s.get("flight_no", "?") for s in result["sources"]})

        print(f"{'=' * 70}")
        print(f"query      : {query}")
        print(f"flight_no  : {flight_no or '(none)'}")
        print(f"chunks     : {len(chunks)}")
        print(f"flights    : {fn_list}")
        print(f"scores     : {scores}")
        print(f"src_flights: {src_fns}")
        print(f"answer     : {result['answer'][:200]}...")
        print()


if __name__ == "__main__":
    main()
