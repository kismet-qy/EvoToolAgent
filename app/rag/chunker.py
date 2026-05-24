"""Chunker — split page text into per-flight chunks.

Follows LlamaIndex data-model pattern:
  source Document -> chunk/node with metadata.
"""

import re


def chunk_pages(pages: list[dict]) -> list[dict]:
    """Split pages into per-flight chunks with metadata.

    Strategy:
      1. Concatenate all page text.
      2. Split by flight_no header boundaries.
      3. Fall back to fixed-size chunks when no flight_no found.
    """
    if not pages:
        return []

    full_text = "\n".join(p["text"] for p in pages)
    source_file = pages[0].get("source_file", "unknown.pdf")

    flight_chunks = _split_by_flight_header(full_text, source_file)

    if flight_chunks:
        return flight_chunks

    return _split_by_size(full_text, source_file)


def _split_by_flight_header(text: str, source_file: str) -> list[dict]:
    """Split text at flight header boundaries.

    PDF headers look like: MU201 — Shanghai Hongqiao -> Beijing Capital
    We use the em-dash (—) after the flight number as the split anchor
    to avoid splitting on flight_no mentions inside body text.
    """
    # Split on em-dash that follows a flight number
    em_dash = "—"
    pattern = re.compile(rf'(MU\d{{3}})\s+{em_dash}\s+')

    parts = pattern.split(text)
    # parts = ['', 'MU201', 'Shanghai...', 'MU202', 'Shanghai...', ...]

    chunks: list[dict] = []
    idx = 0
    seen_flights: set[str] = set()

    for i in range(1, len(parts), 2):
        flight_no = parts[i].upper()
        body = parts[i + 1].strip() if i + 1 < len(parts) else ""

        if body and flight_no not in seen_flights:
            seen_flights.add(flight_no)
            idx += 1
            chunk_id = f"{source_file.replace('.pdf','')}_p001_c{idx:03d}"
            route = _extract_route(f"{flight_no} {body}")

            chunks.append({
                "chunk_id": chunk_id,
                "source_file": source_file,
                "page": 1,
                "text": f"{flight_no}: {body[:1200]}",
                "flight_no": flight_no,
                "route": route or "",
            })

    return chunks


def _split_by_size(text: str, source_file: str, chunk_size: int = 800) -> list[dict]:
    """Fixed-size fallback chunking."""
    words = text.split()
    chunks: list[dict] = []
    idx = 0

    for i in range(0, len(words), chunk_size):
        chunk_text = " ".join(words[i:i + chunk_size])
        idx += 1
        chunk_id = f"{source_file.replace('.pdf','')}_p001_c{idx:03d}"
        fn_match = re.search(r'MU\d{3}', chunk_text, re.IGNORECASE)
        flight_no = fn_match.group(0).upper() if fn_match else ""
        route = _extract_route(chunk_text) if flight_no else ""

        chunks.append({
            "chunk_id": chunk_id,
            "source_file": source_file,
            "page": 1,
            "text": chunk_text,
            "flight_no": flight_no,
            "route": route,
        })

    return chunks


def _extract_route(text: str) -> str:
    """Extract route string from text."""
    m = re.search(
        r'([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)\s*->\s*([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)',
        text,
    )
    if m:
        return f"{m.group(1)} -> {m.group(2)}"
    return ""
