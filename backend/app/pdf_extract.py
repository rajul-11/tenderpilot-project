"""Page-wise text extraction. Always keeps the page number with the text.

PyMuPDF (fitz) is the primary backend, as in the brief. pdfplumber is a fallback so the
code still runs where PyMuPDF is not installed.
"""
from __future__ import annotations

import re


_PAGE_FOOTER = re.compile(r"^\s*(page\s+)?\d+\s*(/|of)\s*\d+\s*$", re.IGNORECASE)  # "10 / 12", "Page 3 of 9"
_CID = re.compile(r"\(cid:\d+\)")
_DEVANAGARI = re.compile(r"[ऀ-ॿ]+")


def clean_page_text(text: str) -> str:
    """Remove unreadable Hindi residue from bilingual tenders (e.g. GeM bid documents).

    Some PDFs give '(cid:63)' placeholders and Devanagari text with doubled letters. The English
    text on the same page is fine, so we drop only the garbage. The original PDF is still what the
    person sees in the evidence viewer; this cleaned text is only used for the AI and the quote check.
    """
    text = _CID.sub(" ", text)
    text = _DEVANAGARI.sub(" ", text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines
                     if ln and re.search(r"[A-Za-z0-9]", ln) and not _PAGE_FOOTER.match(ln))


def extract_pages(pdf_path: str) -> list[str]:
    """Return a list of page texts. Index 0 is page 1."""
    try:
        import fitz  # PyMuPDF

        with fitz.open(pdf_path) as doc:
            raw = [page.get_text("text") for page in doc]
    except ImportError:
        import pdfplumber

        with pdfplumber.open(pdf_path) as pdf:
            raw = [(p.extract_text() or "") for p in pdf.pages]
    return [clean_page_text(t) for t in raw]


def normalize(text: str) -> str:
    """Collapse whitespace and unify quotes/dashes so evidence checks are not brittle."""
    text = text.replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"')
    text = text.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", text).strip().lower()


def _squash(text: str) -> str:
    """Normalise and drop ALL whitespace. Some PDFs (GeM bid documents) break lines in the middle
    of words ("Contract a" / "nd delivery"), so a correct quote would not match with spaces kept."""
    return re.sub(r"\s+", "", normalize(text))


def evidence_on_page(pages: list[str], page: int, snippet: str) -> bool:
    """True if `snippet` appears (after normalisation) on the stated 1-based page.

    This is the guard against the LLM inventing evidence or citing the wrong page.
    """
    if page < 1 or page > len(pages):
        return False
    needle = _squash(snippet)
    return bool(needle) and needle in _squash(pages[page - 1])


def find_page(pages: list[str], snippet: str) -> int | None:
    """Locate a snippet when the LLM gave the wrong page. Returns 1-based page or None."""
    needle = _squash(snippet)
    if not needle:
        return None
    for i, text in enumerate(pages, start=1):
        if needle in _squash(text):
            return i
    # a clause can start at the bottom of one page and finish at the top of the next
    for i in range(len(pages) - 1):
        if needle in _squash(pages[i]) + _squash(pages[i + 1]):
            return i + 1
    return None
