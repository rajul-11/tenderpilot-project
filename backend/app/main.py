"""FastAPI app. Thin wiring over the tested modules.

Run:  uvicorn app.main:app --reload
Demo: POST /demo/load  -> loads Shree Tech profile + sample tender (no LLM needed)

NOTE: written without FastAPI installed in the authoring environment, so the HTTP layer has
only been syntax-checked there. Run `python -m pytest` for the tested core, then hit /docs.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
from datetime import date
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import db
from .extraction import extract_requirements
from .matching import (build_checklist, build_proposal, build_tasks, checklist_summary, match_all,
                       tasks_summary)
from .pdf_extract import extract_pages
from .proposal import generate_proposal
from .schemas import (BusinessProfile, ChecklistItem, ChecklistUpdate, ExtractionResult, Task,
                      TaskCreate, TaskUpdate)

ROOT = Path(__file__).resolve().parent.parent
UPLOADS = ROOT / "uploads"
UPLOADS.mkdir(exist_ok=True)

app = FastAPI(title="TenderPilot API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
conn = db.init_db()

DISCLAIMER = "Draft assistance only, not an official eligibility check."


def llm(prompt: str) -> str:
    """Gemini via app/llm_gemini.py. Needs the GEMINI_API_KEY environment variable.
    /analyze?demo=true skips the LLM and uses the saved sample extraction."""
    from .llm_gemini import generate
    return generate(prompt)


def _tender(tender_id: int):
    row = conn.execute("SELECT * FROM tenders WHERE id=?", (tender_id,)).fetchone()
    if not row:
        raise HTTPException(404, "tender not found")
    return row


def _profile() -> BusinessProfile:
    row = conn.execute("SELECT id, profile_json FROM business_profiles ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        raise HTTPException(409, "no business profile yet: PUT /profile first")
    return BusinessProfile.model_validate({**json.loads(row["profile_json"]), "id": row["id"]})


def _extraction(tender_id: int) -> ExtractionResult:
    row = _tender(tender_id)
    if not row["extracted_json"]:
        raise HTTPException(409, "tender not analyzed yet: POST /analyze/{id}")
    return ExtractionResult.model_validate_json(row["extracted_json"])


@app.get("/health")
def health():
    # RENDER_GIT_COMMIT is set by Render, so you can see which commit is really live
    return {"ok": True, "build": os.environ.get("RENDER_GIT_COMMIT", "local")[:7], "disclaimer": DISCLAIMER}


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "PDF only")
    dest = UPLOADS / Path(file.filename).name
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    pages = extract_pages(str(dest))
    cur = conn.execute("INSERT INTO tenders(title,file_path,pages_json) VALUES(?,?,?)",
                       (dest.stem, str(dest), json.dumps(pages)))
    conn.commit()
    return {"tender_id": cur.lastrowid, "pages": len(pages)}


@app.get("/tenders/{tender_id}/pdf")
def tender_pdf(tender_id: int):
    """Serve the original PDF for the evidence split-screen (frontend opens it at #page=N)."""
    return FileResponse(_tender(tender_id)["file_path"], media_type="application/pdf")


@app.get("/tenders/{tender_id}/pages")
def tender_pages(tender_id: int):
    return {"pages": json.loads(_tender(tender_id)["pages_json"])}


@app.post("/analyze/{tender_id}")
def analyze(tender_id: int, demo: bool = False):
    row = _tender(tender_id)
    pages = json.loads(row["pages_json"])
    if demo:
        raw = json.loads((ROOT / "sample" / "sample_requirements.json").read_text())
        from .extraction import validate_extraction
        result, warnings = validate_extraction(raw, pages)
    else:
        try:
            result, warnings = extract_requirements(pages, llm)
        except RuntimeError as e:  # missing key, API error, or unparseable output
            raise HTTPException(502, str(e))
        except Exception as e:  # safety net: never show a bare 500 for an AI-step failure
            raise HTTPException(502, f"Unexpected error in the AI step: {type(e).__name__}: {e}")
    db.save_requirements(conn, tender_id, result)  # also sets requirement ids
    return {"result": result, "warnings": warnings}


@app.put("/profile")
def put_profile(profile: BusinessProfile):
    cur = conn.execute(
        "INSERT INTO business_profiles(name,sector,years_active,turnover,registrations,profile_json)"
        " VALUES(?,?,?,?,?,?)",
        (profile.name, profile.sector, profile.years_active, profile.avg_annual_turnover,
         profile.registrations.model_dump_json(), profile.model_dump_json()))
    conn.commit()
    db.clear_proposal_drafts(conn)  # drafts were written from the old profile
    return {"id": cur.lastrowid}


@app.get("/profile")
def get_profile():
    return _profile()


@app.post("/match/{tender_id}")
def match(tender_id: int, background: BackgroundTasks):
    matched = match_all(_extraction(tender_id), _profile())
    # Start writing the proposal now: Gemini needs 10-60 s, so it is usually saved before the person opens it
    background.add_task(_prefetch_proposal, tender_id)
    return {"requirements": matched, "disclaimer": DISCLAIMER}


def _checklist(tender_id: int) -> list[ChecklistItem]:
    rows = db.get_checklist(conn, tender_id)
    if not rows:  # first request: build from the required documents and the profile, then keep it
        db.seed_checklist(conn, tender_id, build_checklist(_extraction(tender_id), _profile()))
        rows = db.get_checklist(conn, tender_id)
    return [ChecklistItem(**r) for r in rows]


def _checklist_response(tender_id: int):
    items = _checklist(tender_id)
    return {"items": items, "summary": checklist_summary(items)}


@app.get("/checklist/{tender_id}")
def checklist(tender_id: int):
    return _checklist_response(tender_id)


@app.patch("/checklist/{tender_id}/items/{item_id}")
def checklist_update(tender_id: int, item_id: int, body: ChecklistUpdate):
    _checklist(tender_id)  # makes sure the checklist exists
    if not db.update_checklist_item(conn, tender_id, item_id, status=body.status, note=body.note):
        raise HTTPException(404, "checklist item not found")
    return _checklist_response(tender_id)


@app.post("/checklist/{tender_id}/items/{item_id}/upload")
async def checklist_upload(tender_id: int, item_id: int, file: UploadFile = File(...)):
    _checklist(tender_id)
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in {".pdf", ".png", ".jpg", ".jpeg"}:
        raise HTTPException(400, "PDF, PNG or JPG only")
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "File is larger than 10 MB")
    folder = UPLOADS / "documents"
    folder.mkdir(exist_ok=True)
    dest = folder / f"{tender_id}_{item_id}_{name}"
    dest.write_bytes(data)
    ok = db.update_checklist_item(
        conn, tender_id, item_id, status="uploaded", file_name=name, file_path=str(dest),
        note="File received. TenderPilot has not checked its contents, so review it yourself.")
    if not ok:
        dest.unlink(missing_ok=True)
        raise HTTPException(404, "checklist item not found")
    return _checklist_response(tender_id)


def _tasks(tender_id: int) -> list[Task]:
    rows = db.get_tasks(conn, tender_id)
    if not rows:  # first request: back-plan from the deadline, then keep it
        ex = _extraction(tender_id)
        if not ex.deadline:
            raise HTTPException(409, "no deadline extracted for this tender")
        db.seed_tasks(conn, tender_id, build_tasks(ex.deadline))
        rows = db.get_tasks(conn, tender_id)
    return [Task(**r) for r in rows]


def _tasks_response(tender_id: int):
    items = _tasks(tender_id)
    return {"tasks": items, "summary": tasks_summary(items)}


@app.get("/tasks/{tender_id}")
def tasks(tender_id: int):
    return _tasks_response(tender_id)


@app.post("/tasks/{tender_id}")
def task_create(tender_id: int, body: TaskCreate):
    _tasks(tender_id)  # makes sure the plan exists
    db.add_task(conn, tender_id, body.title, body.priority, body.due_date.isoformat())
    return _tasks_response(tender_id)


@app.patch("/tasks/{tender_id}/items/{task_id}")
def task_update(tender_id: int, task_id: int, body: TaskUpdate):
    _tasks(tender_id)
    ok = db.update_task(conn, tender_id, task_id, title=body.title, priority=body.priority,
                        due_date=body.due_date.isoformat() if body.due_date else None,
                        status=body.status)
    if not ok:
        raise HTTPException(404, "task not found")
    return _tasks_response(tender_id)


_PROPOSAL_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _proposal_lock(tender_id: int) -> threading.Lock:
    with _LOCKS_GUARD:
        return _PROPOSAL_LOCKS.setdefault(tender_id, threading.Lock())


def _make_proposal(tender_id: int, regenerate: bool = False) -> dict:
    """Return the saved draft, or write one. One writer per tender: if a background job is already
    writing it, a page request waits for that job instead of paying for a second Gemini call."""
    with _proposal_lock(tender_id):
        result = _extraction(tender_id)
        if not regenerate:
            saved = db.get_proposal_draft(conn, tender_id)
            if saved:
                return {"sections": saved["sections"], "source": saved["source"], "disclaimer": DISCLAIMER}
        profile = _profile()
        sections, source, note = generate_proposal(result, match_all(result, profile), profile, llm)
        if source == "ai":
            db.save_proposal_draft(conn, tender_id, sections, source)
        return {"sections": sections, "source": source, "note": note, "disclaimer": DISCLAIMER}


def _prefetch_proposal(tender_id: int) -> None:
    try:
        _make_proposal(tender_id)
    except Exception as e:  # a failed prefetch must never affect the request that started it
        print(f"[proposal] prefetch failed for tender {tender_id}: {type(e).__name__}: {e}", flush=True)


@app.get("/proposal/{tender_id}")
def proposal(tender_id: int, regenerate: bool = False):
    """AI-written draft (Gemini, from the profile and tender only), saved so reopening is instant.

    Writing starts in the background after POST /match, so this usually returns at once. If Gemini is
    unavailable the basic template is returned with "source": "template" and a "note"; a template is
    not saved, so the next request tries the AI again. ?regenerate=true forces a rewrite."""
    return _make_proposal(tender_id, regenerate)


@app.post("/demo/load")
def demo_load():
    """One-click demo mode: profile + sample tender + analysis, no live upload or LLM."""
    prof = BusinessProfile.model_validate_json((ROOT / "data" / "shree_tech_profile.json").read_text())
    put_profile(prof)
    src = ROOT / "sample" / "sample_tender.pdf"
    dest = UPLOADS / src.name
    shutil.copyfile(src, dest)
    pages = extract_pages(str(dest))
    cur = conn.execute("INSERT INTO tenders(title,file_path,pages_json) VALUES(?,?,?)",
                       (src.stem, str(dest), json.dumps(pages)))
    conn.commit()
    analyze(cur.lastrowid, demo=True)
    return {"tender_id": cur.lastrowid}
