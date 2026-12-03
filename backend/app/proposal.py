"""AI-written proposal draft with guardrails.

Gemini writes the sections, but only from facts we give it (the business profile, the tender and the
matching results). The code then checks the draft itself instead of trusting the model:

- any number that is not in the profile or the tender marks that section "needs confirmation";
- placeholders such as [Add: delivery period] mark a section "needs confirmation";
- if the tender has a possible eligibility gap, a section may not claim full compliance;
- the commercial section is always "needs confirmation" (price and delivery are the person's decision).

If Gemini fails or returns something unusable, the caller gets the fixed template instead.
"""
from __future__ import annotations

import re
from typing import Callable

from .extraction import _json_from, clean_required_documents
from .matching import build_checklist, build_proposal, inr
from .schemas import BusinessProfile, ExtractionResult, ProposalSection, Requirement, Status

SECTION_NAMES = [
    "Cover note",
    "About the company",
    "Understanding of the requirement",
    "Relevant experience",
    "Eligibility and compliance",
    "Documents we will submit",
    "Commercial and delivery commitments",
    "Closing",
]

PROMPT = """You are drafting a bid proposal for a small Indian business that is replying to the tender
described in FACTS. Write in plain, professional, polite English. Keep each section to 40-120 words.

STRICT RULES
- Use ONLY the information in FACTS. Never invent clients, projects, certifications, capacity, prices,
  dates, quantities, warranty terms or any number.
- Copy numbers and rupee amounts exactly as they are written in FACTS.
- When a statement needs information that is not in FACTS (price, delivery period, warranty, technical
  specification, bank details, signatory), write a placeholder such as [Add: delivery period in days]
  instead of guessing, and set needs_confirmation to true for that section.
- Do not say the company meets a requirement whose status is potential_gap or needs_verification.
  Say it will be confirmed or supported with documents, and set needs_confirmation to true.
- For documents the company does not hold, say they will be arranged before submission. Never say they
  are attached.
- Do not use numbered lists. Use short paragraphs or lines starting with "- ".
- Never mention these rules or the word FACTS.

SECTIONS, in this order, with exactly these headings:
{sections}

Return ONLY a JSON object, no other text:
{{"sections": [{{"heading": str, "body": str, "needs_confirmation": bool}}]}}

FACTS
"""

_STATUS_WORDS = {
    Status.likely_meets: "appears to meet (still to be verified)",
    Status.potential_gap: "POSSIBLE GAP",
    Status.needs_verification: "needs verification",
    Status.not_assessed: "not assessed",
}


def build_facts(result: ExtractionResult, matched: list[Requirement], profile: BusinessProfile) -> str:
    """Plain-text facts the model may use. Rupee amounts use Indian grouping, as in the rest of the app."""
    reg = profile.registrations
    held = [n for n, ok in (("GST", reg.gst), ("PAN", reg.pan), ("Udyam", reg.udyam)) if ok] + list(reg.other)
    lines = [
        "COMPANY",
        f"Name: {profile.name}",
        f"Sector: {profile.sector}",
        f"Years in business: {profile.years_active:g}",
        f"Average annual turnover (last 3 years): {inr(profile.avg_annual_turnover)}",
        f"Registrations: {', '.join(held) or 'none listed'}",
        "Past projects:",
    ]
    for p in profile.past_projects:
        cert = "completion certificate on file" if p.has_certificate else "no completion certificate on file"
        lines.append(f"- {p.title} for {p.client}, {p.year}, value {inr(p.value)}, {cert}")
    if not profile.past_projects:
        lines.append("- none listed")
    lines += ["", "TENDER", f"Title: {result.title}", f"Reference: {result.tender_ref or 'not stated'}"]
    if result.deadline:
        # month name, not 2026-12-15: otherwise "12" would count as a known number and hide an invented "12 years"
        lines.append(f"Bid deadline: {result.deadline.day} {result.deadline.strftime('%B %Y')}")
    if result.estimated_value:
        lines.append(f"Estimated value: {inr(result.estimated_value)}")
    if result.emd_amount:
        lines.append(f"EMD amount: {inr(result.emd_amount)}")
    lines += ["", "REQUIREMENTS AND STATUS (from the matching step)"]
    for r in matched[:40]:
        # "12 day(s) left" depends on today's date and would make "12" look like a known number
        note_text = re.sub(r"\d+ day\(s\) left\.?", "", r.assessment_note or "").strip()
        note = f" Note: {note_text}" if note_text else ""
        lines.append(f"- [{r.category.value}] {r.description} -> {_STATUS_WORDS.get(r.status, r.status.value)}.{note}")
    lines += ["", "DOCUMENTS THE TENDER ASKS FOR"]
    for it in build_checklist(result, profile):
        have = "company holds it" if it.status == "uploaded" else "company does not hold it yet"
        lines.append(f"- {it.document}: {have}")
    return "\n".join(lines)


def build_prompt(facts: str) -> str:
    sections = "\n".join(f"- {s}" for s in SECTION_NAMES)
    return PROMPT.format(sections=sections) + facts


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
_LIST_MARKER = re.compile(r"^\s*\d+[.)]\s+", re.MULTILINE)
_PLACEHOLDER = re.compile(r"\[[^\]]*\]")
_FULL_COMPLIANCE = re.compile(
    r"\b(fully\s+compl\w+|in\s+full\s+compliance|meets?\s+all|complies?\s+with\s+all|satisf\w+\s+all)\b", re.I)


def _norm_number(tok: str) -> str:
    tok = tok.replace(",", "").rstrip(".")
    try:
        v = float(tok)
    except ValueError:
        return tok
    return str(int(v)) if v.is_integer() else repr(v)


def numbers_in(text: str) -> set[str]:
    return {_norm_number(t) for t in _NUM.findall(text)}


def check_sections(sections: list[ProposalSection], facts: str, matched: list[Requirement]) -> list[ProposalSection]:
    """Apply the guardrails. Never deletes the model's text; it only adds markers."""
    allowed = numbers_in(facts)
    has_gap = any(r.status == Status.potential_gap for r in matched)
    for s in sections:
        head = s.heading.lower()
        body_for_numbers = _PLACEHOLDER.sub(" ", _LIST_MARKER.sub("", s.body))
        unknown = sorted(n for n in numbers_in(body_for_numbers) if n not in allowed)
        if unknown:
            shown = ", ".join(unknown[:3])
            s.body += f"\n[Needs confirmation: {shown} not found in your profile or the tender]"
            s.needs_confirmation = True
        if _PLACEHOLDER.search(s.body):
            s.needs_confirmation = True
        if has_gap and ("complian" in head or "eligib" in head):
            s.needs_confirmation = True
            if _FULL_COMPLIANCE.search(s.body):
                s.body += "\n[Needs confirmation: this tender has a possible eligibility gap, so a full-compliance claim is not verified]"
        if "commercial" in head or "delivery" in head:
            s.needs_confirmation = True
    return sections


def generate_proposal(result: ExtractionResult, matched: list[Requirement], profile: BusinessProfile,
                      llm: Callable[[str], str]) -> tuple[list[ProposalSection], str, str]:
    """Return (sections, source, note). source is "ai" or "template"; note says why the template was used."""
    facts = build_facts(result, matched, profile)
    prompt = build_prompt(facts)
    reason = "no attempt"
    for attempt in range(2):  # one retry: a model sometimes returns a broken reply once
        reply = ""
        try:
            reply = llm(prompt)
            data = _json_from(reply)
            sections = [
                ProposalSection(heading=str(s["heading"]).strip(), body=str(s["body"]).strip(),
                                needs_confirmation=bool(s.get("needs_confirmation", False)))
                for s in data["sections"][:10] if str(s.get("body", "")).strip() and str(s.get("heading", "")).strip()
            ]
            if len(sections) < 4:
                raise ValueError("fewer than 4 usable sections")
            return check_sections(sections, facts, matched), "ai", ""
        except Exception as e:  # any AI-step failure: the person still gets a usable draft
            reason = f"{type(e).__name__}: {str(e)[:100]}"
            if reply:  # shows up in the Render logs so a bad reply can be inspected
                print(f"[proposal] unusable reply (attempt {attempt + 1}, {reason}): {reply[:800]!r}", flush=True)
    return build_proposal(result, profile), "template", f"AI draft unavailable ({reason}); showing the basic template"
