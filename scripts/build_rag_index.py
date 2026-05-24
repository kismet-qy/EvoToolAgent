"""Build RAG index: read PDF → extract text → chunk → save JSON index.

Usage:
  python scripts/build_rag_index.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.rag.pdf_loader import load_pdf_pages
from app.rag.chunker import chunk_pages


def main():
    pdf_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "rag_sources", "flight_knowledge_20.pdf"
    )
    output_dir = os.path.join(os.path.dirname(__file__), "..", "data", "rag_index")
    output_path = os.path.join(output_dir, "flight_chunks.json")

    os.makedirs(output_dir, exist_ok=True)

    print(f"Loading PDF: {pdf_path}")
    pages = load_pdf_pages(pdf_path)
    print(f"  Pages loaded: {len(pages)}")

    print("Chunking...")
    chunks = chunk_pages(pages)
    print(f"  Chunks created: {len(chunks)}")

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=2)

    print(f"Index saved: {output_path}")
    print(f"  Chunk count: {len(chunks)}")


if __name__ == "__main__":
    main()
