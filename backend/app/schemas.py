"""JSON contracts shared with the frontend (Member A). Agree on these on Day 1.

Money is always whole rupees (int). 50 lakh = 5_000_000.
"""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field


class Category(str, Enum):
    eligibility = "eligibility"
    turnover = "turnover"
    experience = "experience"
    emd = "emd"
    documents = "documents"
    deadline = "deadline"
    commercial = "commercial"  # payment terms, penalties, delivery, warranty
    technical = "technical"
    other = "other"


class Status(str, Enum):
    likely_meets = "likely_meets"            # green
    potential_gap = "potential_gap"          # red
    needs_verification = "needs_verification"  # amber
    not_assessed = "not_assessed"            # grey


class Criterion(BaseModel):
    """Machine-checkable form of a requirement. Optional: only set when numeric/date."""
    type: Literal["min_turnover", "min_years", "min_project_value", "deadline", "emd_amount"]
    value: float | str  # rupees, years, or ISO date string
    note: Optional[str] = None


class Requirement(BaseModel):
    id: Optional[int] = None
    category: Category
    description: str
    evidence_page: int = Field(ge=1, description="1-based page number")
    evidence_text: str = Field(min_length=5, description="Verbatim passage from that page")
    confidence: float = Field(ge=0, le=1, default=0.8)
    criterion: Optional[Criterion] = None
    # filled by /match
    status: Status = Status.not_assessed
    assessment_note: str = ""
    # red-flag view (filled by /match): watch = amber, high = red
    risk: Literal["none", "watch", "high"] = "none"
    risk_reason: str = ""
    profile_value: Optional[str] = None  # for Gap Radar side-by-side
    tender_value: Optional[str] = None


class ExtractionResult(BaseModel):
    title: str
    tender_ref: Optional[str] = None
    deadline: Optional[date] = None
    estimated_value: Optional[int] = None
    emd_amount: Optional[int] = None
    requirements: list[Requirement]
    required_documents: list[str] = []


class Registrations(BaseModel):
    gst: bool = False
    pan: bool = False
    udyam: bool = False
    other: list[str] = []


class PastProject(BaseModel):
    title: str
    client: str
    value: int
    year: int
    has_certificate: bool = False


class BusinessProfile(BaseModel):
    id: Optional[int] = None
    name: str
    sector: str
    years_active: float
    avg_annual_turnover: int  # average of last 3 FY, rupees
    registrations: Registrations
    past_projects: list[PastProject] = []
    documents_held: list[str] = []  # e.g. "GST certificate", "PAN card"


class ChecklistItem(BaseModel):
    id: Optional[int] = None
    requirement_id: Optional[int] = None
    document: str
    status: Literal["uploaded", "missing", "needs_review"] = "missing"
    note: str = ""
    file_name: Optional[str] = None  # set after a file is uploaded for this item


class ChecklistUpdate(BaseModel):
    """Body of PATCH /checklist/{tender_id}/items/{item_id}. Send only what changes."""
    status: Optional[Literal["uploaded", "missing", "needs_review"]] = None
    note: Optional[str] = None


class Task(BaseModel):
    id: Optional[int] = None
    title: str
    priority: Literal["high", "medium", "low"] = "medium"
    due_date: date
    status: Literal["todo", "in_progress", "done"] = "todo"


class TaskUpdate(BaseModel):
    """Body of PATCH /tasks/{tender_id}/items/{task_id}. Send only what changes."""
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    priority: Optional[Literal["high", "medium", "low"]] = None
    due_date: Optional[date] = None
    status: Optional[Literal["todo", "in_progress", "done"]] = None


class TaskCreate(BaseModel):
    """Body of POST /tasks/{tender_id}: add your own task to the plan."""
    title: str = Field(min_length=1, max_length=200)
    priority: Literal["high", "medium", "low"] = "medium"
    due_date: date


class ProposalSection(BaseModel):
    heading: str
    body: str
    needs_confirmation: bool = False  # drives the yellow marker in the editor
