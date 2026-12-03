"""Deterministic matching (numbers/dates in plain Python) plus checklist and back-planned tasks.

Text-only criteria (e.g. "valid GST registration") that cannot be checked from the profile
fields become needs_verification. Wording avoids claiming official eligibility.
"""
from __future__ import annotations

from datetime import date, timedelta

from .schemas import (
    BusinessProfile,
    ChecklistItem,
    Category,
    ExtractionResult,
    ProposalSection,
    Requirement,
    Status,
    Task,
)


def inr(n: float) -> str:
    """Format rupees in Indian digit grouping, e.g. 5000000 -> Rs 50,00,000."""
    n = int(n)
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return f"Rs {'-' if n < 0 else ''}{s}"


def checklist_summary(items) -> dict:
    """Counts for the readiness dashboard."""
    counts = {"uploaded": 0, "missing": 0, "needs_review": 0}
    for i in items:
        counts[i.status] += 1
    return {"total": len(items), **counts}


def tasks_summary(tasks, today: date | None = None) -> dict:
    """Counts for the readiness dashboard. Overdue = not done and due before today."""
    today = today or date.today()
    counts = {"todo": 0, "in_progress": 0, "done": 0}
    overdue = 0
    open_dates = []
    for t in tasks:
        counts[t.status] += 1
        if t.status != "done":
            open_dates.append(t.due_date)
            if t.due_date < today:
                overdue += 1
    return {"total": len(tasks), **counts, "overdue": overdue,
            "next_due": min(open_dates).isoformat() if open_dates else None}


def _match_core(req: Requirement, profile: BusinessProfile, today: date | None = None) -> Requirement:
    today = today or date.today()
    out = req.model_copy(deep=True)
    c = req.criterion

    if c is None:
        # text criteria: check obvious registration keywords, else leave for verification
        text = req.description.lower()
        reg = profile.registrations
        if "exempt" in text:
            # An exemption is a benefit to check, not a requirement the profile "meets".
            out.status = Status.needs_verification
            out.assessment_note = (
                "Your profile lists Udyam, so you may qualify for this exemption. "
                "Confirm the conditions and attach the certificate."
                if reg.udyam else
                "This exemption is for MSEs with Udyam registration, which your profile does not list. "
                "Plan to pay the EMD.")
        elif "gst" in text and "pan" in text:
            ok = reg.gst and reg.pan
            out.status = Status.likely_meets if ok else Status.potential_gap
            out.assessment_note = ("Profile lists GST and PAN. Verify certificates are valid and current."
                                   if ok else "Profile does not list GST and/or PAN.")
        elif "udyam" in text:
            out.status = Status.likely_meets if reg.udyam else Status.potential_gap
            out.assessment_note = ("Profile lists Udyam. Verify certificate is valid."
                                   if reg.udyam else "Profile does not list Udyam registration.")
        elif req.category in (Category.documents, Category.commercial, Category.technical):
            out.status = Status.needs_verification if req.category == Category.documents else Status.not_assessed
            out.assessment_note = ("Not found in profile documents. Confirm you can provide it."
                                   if req.category == Category.documents else "Contract term. Read and decide.")
        else:
            out.status = Status.needs_verification
            out.assessment_note = "Cannot be checked from the profile. Please verify manually."
        return out

    if c.type == "min_turnover":
        need, have = float(c.value), profile.avg_annual_turnover
        out.tender_value, out.profile_value = inr(need), inr(have)
        if have >= need:
            out.status, out.assessment_note = Status.likely_meets, "Stated turnover meets the requirement. Verify with CA certificate."
        else:
            out.status = Status.potential_gap
            out.assessment_note = f"Stated turnover is {inr(need - have)} below the requirement."
    elif c.type == "min_years":
        need, have = float(c.value), profile.years_active
        out.tender_value, out.profile_value = f"{need:g} years", f"{have:g} years"
        ok = have >= need
        out.status = Status.likely_meets if ok else Status.potential_gap
        out.assessment_note = ("Years in business meet the requirement. Domain experience still needs proof."
                               if ok else f"Profile shows {have:g} years, {need:g} required.")
    elif c.type == "min_project_value":
        need = float(c.value)
        best = max(profile.past_projects, key=lambda p: p.value, default=None)
        out.tender_value = inr(need)
        out.profile_value = inr(best.value) if best else "No past projects"
        if best is None:
            out.status, out.assessment_note = Status.potential_gap, "No past projects in profile."
        elif best.value >= need:
            out.status = Status.likely_meets if best.has_certificate else Status.needs_verification
            out.assessment_note = ("Largest project meets the value. Certificate on file."
                                   if best.has_certificate else "Largest project meets the value but no certificate is on file.")
        else:
            out.status, out.assessment_note = Status.potential_gap, "Largest listed project is below the required value."
    elif c.type == "deadline":
        d = date.fromisoformat(str(c.value))
        left = (d - today).days
        out.tender_value, out.profile_value = d.isoformat(), today.isoformat()
        if left < 0:
            out.status, out.assessment_note = Status.potential_gap, f"Deadline passed {-left} day(s) ago."
        elif left < 5:
            out.status, out.assessment_note = Status.needs_verification, f"Only {left} day(s) left."
        else:
            out.status, out.assessment_note = Status.likely_meets, f"{left} day(s) left."
    elif c.type == "emd_amount":
        out.tender_value = inr(float(c.value))
        out.status = Status.needs_verification
        out.assessment_note = ("Check whether the MSE/Udyam EMD exemption applies, otherwise arrange the deposit."
                               if profile.registrations.udyam else "Arrange the deposit before the deadline.")
    return out


# Red-flag rules: (keywords, level, plain-language reason). First matching rule wins, so the
# "high" rules come first. Only commercial and EMD clauses are tagged. These are prompts to
# read the clause carefully, not legal advice.
_RISK_RULES = [
    (("liquidated damages", "per week of delay", "penalty"), "high",
     "Late delivery is penalised. Make sure you can meet the delivery date before bidding."),
    (("rejected without", "without further notice", "disqualif"), "high",
     "A missing or invalid item gets the whole bid rejected."),
    (("performance security", "performance guarantee"), "watch",
     "Extra money must be locked up soon after you win."),
    (("cancel",), "watch",
     "The buyer can cancel at any stage, so your bid effort may be wasted."),
    (("payment shall be made", "payment made within", "subject to satisfactory"), "watch",
     "Payment depends on the buyer accepting the goods. Plan your cash flow."),
    (("delivery and installation", "delivery shall be completed"), "watch",
     "The delivery window is short. Check stock and logistics."),
]
_RISK_CATEGORIES = (Category.commercial, Category.emd)


def _tag_risk(req: Requirement) -> Requirement:
    if req.category not in _RISK_CATEGORIES:
        return req
    text = " ".join(f"{req.description} {req.evidence_text}".lower().split())
    for words, level, reason in _RISK_RULES:
        if any(w in text for w in words):
            req.risk, req.risk_reason = level, reason
            break
    return req


def match_requirement(req: Requirement, profile: BusinessProfile, today: date | None = None) -> Requirement:
    return _tag_risk(_match_core(req, profile, today))


def match_all(result: ExtractionResult, profile: BusinessProfile, today: date | None = None) -> list[Requirement]:
    return [match_requirement(r, profile, today) for r in result.requirements]


def build_checklist(result: ExtractionResult, profile: BusinessProfile) -> list[ChecklistItem]:
    held = " | ".join(d.lower() for d in profile.documents_held)
    from .extraction import clean_required_documents  # local import: extraction imports schemas only

    items = []
    docs, _ = clean_required_documents(list(result.required_documents))
    for doc in docs:
        key = doc.lower().split("(")[0].strip()
        first = key.split()[0]
        if key in held or first in held:
            items.append(ChecklistItem(document=doc, status="uploaded"))
        else:
            items.append(ChecklistItem(document=doc, status="missing"))
    return items


# (title, days before deadline, priority)
_PLAN = [
    ("Read full tender and confirm eligibility with the issuing office", 12, "high"),
    ("Collect missing documents (certificates, authorisations, declarations)", 9, "high"),
    ("Get CA-certified turnover certificate", 8, "high"),
    ("Arrange EMD or confirm exemption", 6, "high"),
    ("Review and edit proposal draft", 4, "medium"),
    ("Final document check against checklist", 2, "medium"),
    ("Upload bid on the portal", 1, "high"),
]


def build_tasks(deadline: date, today: date | None = None) -> list[Task]:
    """Back-plan from the deadline. Tasks that would fall before today are pulled to today."""
    today = today or date.today()
    tasks = []
    for title, days, prio in _PLAN:
        due = max(deadline - timedelta(days=days), today)
        tasks.append(Task(title=title, priority=prio, due_date=due))
    return sorted(tasks, key=lambda t: t.due_date)


def build_proposal(result: ExtractionResult, profile: BusinessProfile) -> list[ProposalSection]:
    """Sections built only from profile data and tender text. Anything unverified is flagged."""
    projects = "\n".join(f"- {p.title} for {p.client} ({p.year}), value {inr(p.value)}" for p in profile.past_projects)
    return [
        ProposalSection(heading="Cover note",
                        body=f"{profile.name} submits this bid for: {result.title} (ref {result.tender_ref}).",
                        needs_confirmation=False),
        ProposalSection(heading="About the company",
                        body=f"{profile.name} operates in {profile.sector} and has been active for {profile.years_active:g} years.",
                        needs_confirmation=False),
        ProposalSection(heading="Relevant experience",
                        body=projects or "No past projects on file. [Needs confirmation]",
                        needs_confirmation=not all(p.has_certificate for p in profile.past_projects)),
        ProposalSection(heading="Compliance statement",
                        body="[Needs confirmation] We confirm compliance with the eligibility criteria, "
                             "subject to submission of supporting documents.",
                        needs_confirmation=True),
    ]
