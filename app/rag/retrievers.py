"""RAG Retriever abstraction — pluggable backends for flight document retrieval.

MetadataKeywordRetriever: wraps existing keyword/BM25-style scoring (default).
BM25FlightRetriever: local BM25 with metadata pre-filtering (no external deps).
"""

import json
import math
import re
from abc import ABC, abstractmethod
from pathlib import Path


# ── Flight number pattern ──────────────────────────────────────────────────────
_FLIGHT_NO_PATTERN = re.compile(
    r'(?:MU|CZ|CA|HU|FM|ZH|HO|3U|GS|MF|SC)\d{3,4}',
    re.IGNORECASE,
)


def _extract_flight_no(query: str) -> str | None:
    m = _FLIGHT_NO_PATTERN.search(query)
    return m.group(0).upper() if m else None


# ═══════════════════════════════════════════════════════════════════════════════
# Base class
# ═══════════════════════════════════════════════════════════════════════════════

class BaseFlightRetriever(ABC):
    """Abstract retriever for flight knowledge documents."""

    def __init__(self, index_path: str):
        self.index_path = index_path
        self._chunks: list[dict] | None = None

    @property
    def chunks(self) -> list[dict]:
        if self._chunks is None:
            self._chunks = self._load_index()
        return self._chunks

    def _load_index(self) -> list[dict]:
        path = Path(self.index_path)
        if not path.exists():
            return []
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    @abstractmethod
    def search(self, query: str, top_k: int = 3) -> list[dict]:
        """Search chunks for query. Returns list of chunk dicts with 'score' field."""
        ...

    @property
    @abstractmethod
    def backend_name(self) -> str:
        ...


# ═══════════════════════════════════════════════════════════════════════════════
# MetadataKeywordRetriever — wraps existing search_flight_docs
# ═══════════════════════════════════════════════════════════════════════════════

class MetadataKeywordRetriever(BaseFlightRetriever):
    """Wraps the existing keyword/BM25-style search_flight_docs scoring.

    This is the default backend. It preserves the exact same behavior as
    the existing `search_flight_docs()` function.
    """

    @property
    def backend_name(self) -> str:
        return "metadata_keyword"

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        from app.rag.flight_retriever import search_flight_docs
        return search_flight_docs(query, top_k=top_k, index_path=self.index_path)


# ═══════════════════════════════════════════════════════════════════════════════
# BM25FlightRetriever — local BM25 with metadata pre-filtering
# ═══════════════════════════════════════════════════════════════════════════════

class BM25FlightRetriever(BaseFlightRetriever):
    """Local BM25 retrieval with metadata pre-filtering.

    No external dependencies (no rank_bm25). Implements standard BM25:
      score(D,Q) = sum(IDF(qi) * tf(qi,D) * (k1+1) / (tf + k1*(1-b+b*dl/avgdl)))

    Default: k1=1.5, b=0.75.

    Metadata pre-filter: if query has explicit flight_no, only that flight's
    chunks are scored. Unknown flight_no returns empty results.
    """

    def __init__(self, index_path: str, k1: float = 1.5, b: float = 0.75):
        super().__init__(index_path)
        self.k1 = k1
        self.b = b
        self._doc_terms: list[list[str]] | None = None
        self._idf: dict[str, float] | None = None
        self._avgdl: float = 0.0
        self._flight_no_index: dict[str, list[int]] | None = None
        self._built = False

    @property
    def backend_name(self) -> str:
        return "bm25"

    def _tokenize(self, text: str) -> list[str]:
        """Simple tokenizer: CJK char-level + whitespace for English."""
        tokens: list[str] = []
        buf = ""
        for ch in text:
            if '一' <= ch <= '鿿' or '　' <= ch <= '〿':
                if buf:
                    tokens.append(buf.lower())
                    buf = ""
                tokens.append(ch)
            elif ch.isalnum():
                buf += ch
            else:
                if buf:
                    tokens.append(buf.lower())
                    buf = ""
        if buf:
            tokens.append(buf.lower())
        return tokens

    def _build(self):
        """Build BM25 index: compute IDF, doc lengths, flight_no index."""
        if self._built:
            return
        chunks = self.chunks
        N = len(chunks)
        if N == 0:
            self._built = True
            return

        # Tokenize all docs
        self._doc_terms = []
        doc_lens = []
        df: dict[str, int] = {}
        self._flight_no_index = {}

        for i, c in enumerate(chunks):
            text = c.get("text", "")
            terms = self._tokenize(text)
            self._doc_terms.append(terms)
            doc_lens.append(len(terms))

            unique = set(terms)
            for t in unique:
                df[t] = df.get(t, 0) + 1

            fn = c.get("flight_no", "").upper()
            if fn:
                if fn not in self._flight_no_index:
                    self._flight_no_index[fn] = []
                self._flight_no_index[fn].append(i)

        # Compute IDF
        self._idf = {}
        for t, dft in df.items():
            # Smooth IDF: log((N - df + 0.5) / (df + 0.5) + 1)
            self._idf[t] = math.log((N - dft + 0.5) / (dft + 0.5) + 1.0)

        self._avgdl = sum(doc_lens) / N if N else 1.0
        self._built = True

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        self._build()
        chunks = self.chunks
        if not chunks:
            return []

        query_terms = self._tokenize(query)
        query_fn = _extract_flight_no(query)

        # ── Metadata pre-filter by flight_no ──
        if query_fn and self._flight_no_index:
            candidate_indices = self._flight_no_index.get(query_fn, [])
            # If flight_no not in index, return empty — no fallback
            if not candidate_indices:
                return []
        else:
            candidate_indices = list(range(len(chunks)))

        # ── BM25 scoring ──
        scored: list[tuple[int, float]] = []
        k1, b = self.k1, self.b
        avgdl = self._avgdl

        for idx in candidate_indices:
            if idx >= len(self._doc_terms):
                continue
            doc_terms = self._doc_terms[idx]
            dl = len(doc_terms)
            if dl == 0:
                continue

            # Count term frequencies in doc
            tf_map: dict[str, int] = {}
            for t in doc_terms:
                tf_map[t] = tf_map.get(t, 0) + 1

            score = 0.0
            for qt in query_terms:
                if qt not in self._idf:
                    continue
                idf = self._idf[qt]
                tf = tf_map.get(qt, 0)
                if tf == 0:
                    continue
                numerator = tf * (k1 + 1.0)
                denominator = tf + k1 * (1.0 - b + b * dl / avgdl)
                score += idf * numerator / denominator

            if score > 0:
                # Exact flight_no match bonus (dominates scoring)
                if query_fn and chunks[idx].get("flight_no", "").upper() == query_fn:
                    score += 20.0
                scored.append((idx, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        top = scored[:top_k]

        result = []
        for idx, s in top:
            c = dict(chunks[idx])
            c["score"] = round(s, 2)
            result.append(c)
        return result


# ═══════════════════════════════════════════════════════════════════════════════
# Factory
# ═══════════════════════════════════════════════════════════════════════════════

def get_flight_retriever(
    index_path: str | None = None,
    backend: str | None = None,
) -> BaseFlightRetriever:
    """Factory for flight document retrievers.

    Args:
        index_path: Path to chunk index JSON. If None, uses default 20-record index.
        backend: "metadata_keyword" or "bm25". If None, reads RAG_RETRIEVER_BACKEND config.

    Returns:
        A BaseFlightRetriever instance.
    """
    if index_path is None:
        index_path = str(
            Path(__file__).parent.parent.parent
            / "data" / "rag_index" / "flight_chunks.json"
        )
    if backend is None:
        from app.core.config import settings
        backend = settings.RAG_RETRIEVER_BACKEND

    if backend == "bm25":
        return BM25FlightRetriever(index_path)
    return MetadataKeywordRetriever(index_path)
