"""PDF Loader — read PDF pages into structured dicts.

Follows LangChain document-loader pattern:
  file → pages → list[dict] with metadata.
"""

from pathlib import Path


def load_pdf_pages(pdf_path: str) -> list[dict]:
    """Load a PDF and return one dict per page.

    Returns:
        [{"page": 1, "text": "...", "source_file": "flight_knowledge_20.pdf"}]
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    import pypdf

    reader = pypdf.PdfReader(str(path))
    pages: list[dict] = []
    source_file = path.name

    for i, page in enumerate(reader.pages, 1):
        text = page.extract_text()
        if text:
            text = text.strip()
        if text:
            pages.append({
                "page": i,
                "text": text,
                "source_file": source_file,
            })

    return pages
