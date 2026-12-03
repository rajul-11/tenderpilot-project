"""LLM structured extraction with validation. Provider-agnostic: pass any `llm(prompt) -> str`.

Safety net: every requirement's evidence_text must appear on its stated page. If the page is
wrong but the text exists elsewhere, the page is corrected. If the text appears nowhere, the
requirement is dropped (and reported) rather than shown with invented evidence.
"""
from __future__ import annotations

import json
import re
from typing import Callable

from pydantic import ValidationError

from .pdf_extract import evidence_on_page, find_page
from .schemas import ExtractionResult

PROMPT = """You extract requirements from an Indian government/PSU tender document.
Return ONLY a JSON object, no prose, matching this shape:

{{
  "title": str, "tender_ref": str|null, "deadline": "YYYY-MM-DD"|null,
  "estimated_value": int|null (rupees), "emd_amount": int|null (rupees),
  "required_documents": [str],
  "requirements": [{{
    "category": one of eligibility|turnover|experience|emd|documents|deadline|commercial|technical|other,
    "description": short plain-language summary,
    "evidence_page": int (1-based, from the PAGE markers),
    "evidence_text": a VERBATIM passage (max 200 chars) copied exactly from that page,
    "confidence": 0..1,
    "criterion": null OR {{"type": min_turnover|min_years|min_project_value|deadline|emd_amount,
                          "value": number in rupees/years, or ISO date for deadline}}
  }}]
}}

Rules: never invent requirements; copy evidence_text exactly; all money in whole rupees
(1 lakh = 100000, 1 crore = 10000000); if unsure, lower the confidence.
Coverage rules:
- One requirement per distinct clause. Do not merge several clauses into one requirement.
- For a list of required documents, add every item to required_documents AND make a separate
  "documents" requirement for each item that needs a special certificate or authorisation
  (for example an OEM / manufacturer authorisation), with its own evidence_text.
- Some bids (for example GeM bid documents) list placeholders such as "Additional Doc 1 (Requested
  in ATC)". Never output a placeholder as a document. Instead read the buyer's Additional Terms and
  Conditions (ATC) pages, find the documents the bidder must submit with the bid (declarations,
  annexures, forms, certificates) and list each by its real name, with its own "documents"
  requirement and evidence_text from that clause. If you cannot find them, leave the placeholder out.
- Include every commercial risk clause as its own "commercial" requirement: penalties and
  liquidated damages, performance security, payment terms, delivery period, warranty, and
  rights to cancel or reject. These are used to warn small businesses about risky terms.
- Keep evidence_text to one clause or sentence (max 200 characters), not a whole section.
- Confidence 1.0 is only for a figure or sentence you copied exactly; use lower values otherwise.

TENDER TEXT:
{pages}
"""


def build_prompt(pages: list[str]) -> str:
    body = "\n\n".join(f"=== PAGE {i} ===\n{t}" for i, t in enumerate(pages, start=1))
    return PROMPT.format(pages=body)


def _json_from(text: str) -> dict:
    """Pull the first JSON object out of an LLM reply.

    Tolerates ```json fences, prose before or after the object, raw line breaks inside strings and
    trailing commas, which models produce even when asked for strict JSON.
    """
    text = text.strip()
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in LLM output")
    body = text[start:]
    decoder = json.JSONDecoder(strict=False)  # strict=False allows raw newlines inside strings
    try:
        obj, _ = decoder.raw_decode(body)  # stops at the end of the first complete object
    except json.JSONDecodeError:
        cleaned = re.sub(r",\s*([}\]])", r"\1", body)  # drop trailing commas
        obj, _ = decoder.raw_decode(cleaned)
    if not isinstance(obj, dict):
        raise ValueError("LLM output is not a JSON object")
    return obj


_PLACEHOLDER_DOC = re.compile(r"^\s*additional\s+doc(ument)?s?\s*[-#]?\s*\d+\b", re.IGNORECASE)
_ATC_NOTE = "Additional documents requested in the buyer's ATC clauses (check the ATC pages)"


def clean_required_documents(docs: list[str]) -> tuple[list[str], int]:
    """Remove 'Additional Doc 1 (Requested in ATC)' style placeholders. They tell the person nothing.

    Returns (documents, number removed). If placeholders were removed and no remaining item already
    points to the ATC, one honest generic line is added so the person still knows to look there.
    """
    kept = [d for d in docs if not _PLACEHOLDER_DOC.match(d or "")]
    removed = len(docs) - len(kept)
    if removed and not any("atc" in d.lower() for d in kept):
        kept.append(_ATC_NOTE)
    return kept, removed


def validate_extraction(raw: dict, pages: list[str]) -> tuple[ExtractionResult, list[str]]:
    """Schema-validate and evidence-check. Returns (result, warnings)."""
    warnings: list[str] = []
    raw = dict(raw)
    docs, removed = clean_required_documents([str(d) for d in raw.get("required_documents") or []])
    if removed:
        raw["required_documents"] = docs
        warnings.append(f"removed {removed} placeholder document(s) such as 'Additional Doc 1'")
    reqs = []
    for item in raw.get("requirements", []):
        try:
            r = ExtractionResult.model_validate({**raw, "requirements": [item]}).requirements[0]
        except ValidationError as e:
            warnings.append(f"dropped (schema): {str(item)[:60]} -> {e.errors()[0]['msg']}")
            continue
        if not evidence_on_page(pages, r.evidence_page, r.evidence_text):
            real = find_page(pages, r.evidence_text)
            if real is None:
                warnings.append(f"dropped (evidence not in document): {r.description[:60]}")
                continue
            warnings.append(f"page corrected {r.evidence_page}->{real}: {r.description[:60]}")
            r.evidence_page = real
        reqs.append(r)
    result = ExtractionResult.model_validate({**raw, "requirements": []})
    result.requirements = reqs
    return result, warnings


def extract_requirements(pages: list[str], llm: Callable[[str], str], retries: int = 1):
    """Call the LLM, parse and validate. Retries once on unparseable output."""
    last_err = None
    for _ in range(retries + 1):
        try:
            return validate_extraction(_json_from(llm(build_prompt(pages))), pages)
        except (ValueError, json.JSONDecodeError, ValidationError) as e:
            last_err = e
    raise RuntimeError(f"LLM extraction failed: {last_err}")
