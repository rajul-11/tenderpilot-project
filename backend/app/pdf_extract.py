"""Page-wise text extraction. Always keeps the page number with the text.

PyMuPDF (fitz) is the primary backend, as in the brief. pdfplumber is a fallback so the
code still runs where PyMuPDF is not installed.
"""
from __future__ import annotations

import re


def extract_pages(pdf_path: str) -> list[str]:
    """Return a list of page texts. Index 0 is page 1."""
    try:
        import fitz  # PyMuPDF

        with fitz.open(pdf_path) as doc:
            return [page.get_text("text") for page in doc]
    except ImportError:
        import pdfplumber

        with pdfplumber.open(pdf_path) as pdf:
            return [(p.extract_text() or "") for p in pdf.pages]


def normalize(text: str) -> str:
    """Collapse whitespace and unify quotes/dashes so evidence checks are not brittle."""
    text = text.replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"')
    text = text.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", text).strip().lower()


def evidence_on_page(pages: list[str], page: int, snippet: str) -> bool:
    """True if `snippet` appears (after normalisation) on the stated 1-based page.

    This is the guard against the LLM inventing evidence or citing the wrong page.
    """
    if page < 1 or page > len(pages):
        return False
    return normalize(snippet) in normalize(pages[page - 1])


def find_page(pages: list[str], snippet: str) -> int | None:
    """Locate a snippet when the LLM gave the wrong page. Returns 1-based page or None."""
    for i, text in enumerate(pages, start=1):
        if normalize(snippet) in normalize(text):
            return i
    return None
