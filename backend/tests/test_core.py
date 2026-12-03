import json
from datetime import date
from pathlib import Path

import pytest

from app.db import init_db
from app.matching import build_checklist, build_proposal, build_tasks, inr, match_all, match_requirement
from app.pdf_extract import evidence_on_page, extract_pages, find_page
from app.schemas import BusinessProfile, Category, ExtractionResult, Requirement, Status

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "sample" / "sample_tender.pdf"


@pytest.fixture(scope="module")
def pages():
    return extract_pages(str(PDF))


@pytest.fixture(scope="module")
def result():
    return ExtractionResult.model_validate_json((ROOT / "sample" / "sample_requirements.json").read_text())


@pytest.fixture(scope="module")
def profile():
    return BusinessProfile.model_validate_json((ROOT / "data" / "shree_tech_profile.json").read_text())


def test_page_count(pages):
    assert len(pages) == 5


def test_every_fixture_evidence_is_on_its_page(pages, result):
    for r in result.requirements:
        assert evidence_on_page(pages, r.evidence_page, r.evidence_text), (r.evidence_page, r.evidence_text)


def test_evidence_check_rejects_wrong_page_and_invented_text(pages):
    assert not evidence_on_page(pages, 1, "minimum average annual turnover of Rs 50,00,000")
    assert not evidence_on_page(pages, 2, "bidder must have ISO 9001 certification")
    assert not evidence_on_page(pages, 99, "anything")
    assert find_page(pages, "minimum average annual turnover") == 2


def test_inr_format():
    assert inr(5000000) == "Rs 50,00,000"
    assert inr(77000) == "Rs 77,000"
    assert inr(4200000) == "Rs 42,00,000"


def test_matching_statuses(result, profile):
    matched = {r.description[:20]: r for r in match_all(result, profile, today=date(2026, 12, 4))}
    by_cat = {}
    for r in match_all(result, profile, today=date(2026, 12, 4)):
        by_cat.setdefault(r.category.value, []).append(r)

    turnover = by_cat["turnover"][0]
    assert turnover.status == Status.potential_gap          # the demo "wow" gap
    assert turnover.tender_value == "Rs 50,00,000" and turnover.profile_value == "Rs 42,00,000"
    assert "Rs 8,00,000 below" in turnover.assessment_note

    exp = {r.criterion.type: r for r in by_cat["experience"]}
    assert exp["min_years"].status == Status.likely_meets
    assert exp["min_project_value"].status == Status.likely_meets

    assert by_cat["deadline"][0].status == Status.likely_meets   # 11 days left
    assert by_cat["emd"][0].status == Status.needs_verification
    assert by_cat["documents"][0].status == Status.needs_verification  # OEM auth not held
    assert all(r.status == Status.not_assessed for r in by_cat["commercial"])
    assert all(r.status == Status.likely_meets for r in by_cat["eligibility"])


def test_no_win_probability_or_official_claims_in_notes(result, profile):
    for r in match_all(result, profile):
        low = r.assessment_note.lower()
        assert "probability" not in low and "you are eligible" not in low and "guaranteed" not in low


def test_checklist(result, profile):
    items = {i.document: i.status for i in build_checklist(result, profile)}
    assert items["GST registration certificate"] == "uploaded"
    assert items["PAN card"] == "uploaded"
    assert items["Udyam registration certificate"] == "uploaded"
    assert items["Manufacturer authorisation certificate (OEM)"] == "missing"
    assert items["CA-certified turnover certificate"] == "missing"


def test_tasks_back_planned(result):
    tasks = build_tasks(date(2026, 12, 15), today=date(2026, 11, 30))
    assert tasks[-1].due_date == date(2026, 12, 14)
    assert tasks[0].due_date == date(2026, 12, 3)
    assert [t.due_date for t in tasks] == sorted(t.due_date for t in tasks)


def test_tasks_never_before_today():
    tasks = build_tasks(date(2026, 12, 15), today=date(2026, 12, 10))
    assert all(t.due_date >= date(2026, 12, 10) for t in tasks)


def test_proposal_flags_unverified(result, profile):
    secs = build_proposal(result, profile)
    assert any(s.needs_confirmation for s in secs)
    assert "Shree Tech Solutions" in secs[0].body


def test_requirement_ids_assigned_and_survive_matching(tmp_path, result, profile):
    from app.db import save_requirements

    conn = init_db(str(tmp_path / "ids.db"))
    conn.execute("INSERT INTO tenders(title,file_path) VALUES('t','x.pdf')")
    res = result.model_copy(deep=True)
    save_requirements(conn, 1, res)
    ids = [r.id for r in res.requirements]
    assert all(isinstance(i, int) for i in ids) and len(set(ids)) == len(ids)

    # what /match does: reload the saved JSON, then match
    stored = ExtractionResult.model_validate_json(
        conn.execute("SELECT extracted_json FROM tenders WHERE id=1").fetchone()["extracted_json"])
    matched = match_all(stored, profile)
    assert [r.id for r in matched] == ids

    # re-analysing replaces rows instead of piling up duplicates
    save_requirements(conn, 1, res)
    assert conn.execute("SELECT COUNT(*) c FROM requirements").fetchone()["c"] == len(ids)
    row = conn.execute("SELECT req_json FROM requirements WHERE id=?", (res.requirements[0].id,)).fetchone()
    assert f'"id":{res.requirements[0].id}' in row["req_json"].replace(" ", "")


def _req(category, description):
    return Requirement(category=category, description=description, evidence_page=1,
                       evidence_text=description[:60])


def test_risk_tagging_on_sample(result, profile):
    matched = match_all(result, profile, today=date(2026, 12, 4))
    find = lambda word: next(r for r in matched if word in r.description)
    assert find("Liquidated").risk == "high"
    assert find("Performance security").risk == "watch"
    assert find("Delivery and installation").risk == "watch"
    assert find("turnover").risk == "none"
    for r in matched:
        assert (r.risk == "none") == (r.risk_reason == "")
        if r.category not in (Category.commercial, Category.emd):
            assert r.risk == "none"


def test_risk_tagging_other_clauses(profile):
    cases = [
        (Category.emd, "Bids without a valid EMD shall be rejected without further notice.", "high"),
        (Category.commercial, "The corporation may cancel the tender at any stage without assigning any reason.", "watch"),
        (Category.commercial, "Payment shall be made within 30 days of acceptance of the goods.", "watch"),
        (Category.emd, "The EMD shall be submitted by online transfer or demand draft before the bid submission deadline.", "none"),
    ]
    for category, text, expected in cases:
        assert match_requirement(_req(category, text), profile).risk == expected, text


def test_emd_exemption_is_a_check_not_a_pass(profile):
    r = _req(Category.emd, "MSEs with valid Udyam registration may claim exemption from EMD, subject to submission of the registration certificate.")
    out = match_requirement(r, profile)
    assert out.status == Status.needs_verification and "exemption" in out.assessment_note.lower()
    assert out.risk == "none"
    no_udyam = profile.model_copy(deep=True)
    no_udyam.registrations.udyam = False
    assert "does not list" in match_requirement(r, no_udyam).assessment_note


def test_checklist_is_stored_editable_and_summarised(tmp_path, result, profile):
    from app.db import get_checklist, save_requirements, seed_checklist, update_checklist_item
    from app.matching import checklist_summary
    from app.schemas import ChecklistItem

    conn = init_db(str(tmp_path / "cl.db"))
    conn.execute("INSERT INTO tenders(title,file_path) VALUES('t','x.pdf')")
    conn.execute("INSERT INTO tenders(title,file_path) VALUES('u','y.pdf')")
    seed_checklist(conn, 1, build_checklist(result, profile))
    rows = get_checklist(conn, 1)
    assert len(rows) == 7 and all(isinstance(r["id"], int) for r in rows)
    items = [ChecklistItem(**r) for r in rows]
    assert checklist_summary(items) == {"total": 7, "uploaded": 3, "missing": 4, "needs_review": 0}

    ca = next(r for r in rows if r["document"].startswith("CA-certified"))
    assert update_checklist_item(conn, 1, ca["id"], status="needs_review", note="asked my CA")
    after = next(r for r in get_checklist(conn, 1) if r["id"] == ca["id"])
    assert after["status"] == "needs_review" and after["note"] == "asked my CA"

    assert update_checklist_item(conn, 1, ca["id"], status="uploaded", file_name="turnover.pdf",
                                 file_path="uploads/documents/1_x_turnover.pdf")
    after = next(r for r in get_checklist(conn, 1) if r["id"] == ca["id"])
    assert after["status"] == "uploaded" and after["file_name"] == "turnover.pdf"
    assert after["note"] == "asked my CA"  # fields that are not sent stay as they were
    summary = checklist_summary([ChecklistItem(**r) for r in get_checklist(conn, 1)])
    assert summary == {"total": 7, "uploaded": 4, "missing": 3, "needs_review": 0}

    assert not update_checklist_item(conn, 1, 9999, status="missing")          # no such item
    assert not update_checklist_item(conn, 2, ca["id"], status="missing")      # other tender's item

    res = result.model_copy(deep=True)
    save_requirements(conn, 1, res)                                            # re-analysis
    assert get_checklist(conn, 1) == []                                        # rebuilt on next request


def test_tasks_are_stored_editable_and_summarised(tmp_path, result):
    from app.db import add_task, get_tasks, save_requirements, seed_tasks, update_task
    from app.matching import tasks_summary
    from app.schemas import Task

    today = date(2026, 12, 1)
    conn = init_db(str(tmp_path / "tk.db"))
    conn.execute("INSERT INTO tenders(title,file_path) VALUES('t','x.pdf')")
    conn.execute("INSERT INTO tenders(title,file_path) VALUES('u','y.pdf')")
    seed_tasks(conn, 1, build_tasks(date(2026, 12, 15), today=today))
    rows = get_tasks(conn, 1)
    assert len(rows) == 7 and all(isinstance(r["id"], int) for r in rows)
    assert [r["due_date"] for r in rows] == sorted(r["due_date"] for r in rows)
    assert tasks_summary([Task(**r) for r in rows], today) == {
        "total": 7, "todo": 7, "in_progress": 0, "done": 0, "overdue": 0, "next_due": "2026-12-03"}

    assert update_task(conn, 1, rows[0]["id"], status="done")
    assert update_task(conn, 1, rows[1]["id"], status="in_progress", priority="low", due_date="2026-11-30")
    rows = get_tasks(conn, 1)
    changed = next(r for r in rows if r["status"] == "in_progress")
    assert changed["priority"] == "low" and changed["due_date"] == "2026-11-30"
    assert changed["title"].startswith("Collect missing documents")  # fields not sent stay as they were
    assert tasks_summary([Task(**r) for r in rows], today) == {
        "total": 7, "todo": 5, "in_progress": 1, "done": 1, "overdue": 1, "next_due": "2026-11-30"}

    new_id = add_task(conn, 1, "Call the CA", "high", "2026-12-02")
    rows = get_tasks(conn, 1)
    assert len(rows) == 8 and any(r["id"] == new_id and r["status"] == "todo" for r in rows)

    assert not update_task(conn, 1, 9999, status="done")                 # no such task
    assert not update_task(conn, 2, rows[0]["id"], status="todo")        # other tender's task

    save_requirements(conn, 1, result.model_copy(deep=True))             # re-analysis
    assert get_tasks(conn, 1) == []                                      # rebuilt on next request


def test_db_schema(tmp_path):
    conn = init_db(str(tmp_path / "t.db"))
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"business_profiles", "tenders", "requirements", "documents",
            "requirement_documents", "tasks", "proposal_drafts"} <= names
    conn.execute("INSERT INTO tenders(title,file_path) VALUES('t','x.pdf')")
    conn.execute("INSERT INTO requirements(tender_id,req_json) VALUES(1,'{}')")
    conn.execute("DELETE FROM tenders WHERE id=1")
    assert conn.execute("SELECT COUNT(*) c FROM requirements").fetchone()["c"] == 0  # cascade works


# ---- real-world bilingual tender (GeM bid document) ----

def test_clean_page_text_drops_hindi_garbage_keeps_english():
    from app.pdf_extract import clean_page_text

    raw = ("(cid:1)बड सं(cid:62)या/Bid Number: GEM/2026/B/8088107\n"
           "(cid:1)(cid:1)बबडड दद(cid:39)(cid:39)ततााववेज़ेज़\n"
           "ममं(cid:32)ं(cid:32)ााललयय//रराा(cid:33)(cid:33)यय ककाा ननाामम/Ministry/State Name Pmo")
    out = clean_page_text(raw)
    assert "cid" not in out
    assert not any("ऀ" <= ch <= "ॿ" for ch in out)
    assert "Bid Number: GEM/2026/B/8088107" in out
    assert "Ministry/State Name Pmo" in out
    assert out.count("\n") == 1  # the all-Hindi line disappears completely


def test_evidence_matches_when_pdf_breaks_words_across_lines():
    pages = ["Date of delivery of the Stores stipulated in the Contract, shall be the essence of the Contract a\n"
             "nd delivery of Stores must be completed by the dates specified therein."]
    assert evidence_on_page(pages, 1, "essence of the Contract and delivery of Stores must be completed")
    assert find_page(pages, "essence of the Contract and delivery of Stores") == 1
    assert not evidence_on_page(pages, 1, "essence of the Contract and payment of Stores")
    assert not evidence_on_page(pages, 1, "   ")


def test_page_footers_are_removed_and_clause_across_two_pages_is_found():
    from app.pdf_extract import clean_page_text

    p1 = clean_page_text("16. CRITERIA\nbids are invited from the OEM or A\nuthorized Dealer of OEM.\n10 / 12")
    p2 = clean_page_text("dealership certificate from OEM shall be submitted along with bid.\n11 / 12")
    assert "10 / 12" not in p1 and "11 / 12" not in p2
    pages = ["unrelated page", p1, p2]
    quote = "bids are invited from the OEM or Authorized Dealer of OEM. dealership certificate from OEM shall be submitted"
    assert not evidence_on_page(pages, 2, quote)          # not wholly on one page...
    assert find_page(pages, quote) == 2                   # ...but found where it starts
    assert find_page(pages, "an invented sentence that is nowhere") is None


def test_checklist_never_lists_placeholder_documents(profile):
    result = ExtractionResult(title="t", requirements=[], required_documents=[
        "OEM Authorization Certificate", "Additional Doc 1 (Requested in ATC)",
        "Additional Doc 2 (Requested in ATC)", "Mandate Form and Annexure-F for GST Declaration"])
    names = [i.document for i in build_checklist(result, profile)]
    assert not any(n.lower().startswith(("additional doc 1", "additional doc 2")) for n in names)
    assert "OEM Authorization Certificate" in names and "Mandate Form and Annexure-F for GST Declaration" in names
    assert sum("ATC" in n for n in names) == 1  # one honest pointer to the ATC pages
