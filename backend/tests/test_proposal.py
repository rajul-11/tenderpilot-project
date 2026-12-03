"""Proposal generator: the guardrails must work whatever the model writes."""
import json
from pathlib import Path

import pytest

from app.db import (clear_proposal_drafts, get_proposal_draft, init_db, save_proposal_draft,
                    save_requirements)
from app.matching import match_all
from app.proposal import SECTION_NAMES, build_facts, build_prompt, generate_proposal, numbers_in
from app.schemas import BusinessProfile, ExtractionResult, ProposalSection, Status

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def result():
    return ExtractionResult.model_validate_json((ROOT / "sample" / "sample_requirements.json").read_text())


@pytest.fixture(scope="module")
def profile():
    return BusinessProfile.model_validate_json((ROOT / "data" / "shree_tech_profile.json").read_text())


@pytest.fixture(scope="module")
def matched(result, profile):
    return match_all(result, profile)


def _draft(**overrides):
    """A well-behaved model reply: every heading present, only numbers from the facts."""
    bodies = {
        "Cover note": "Shree Tech Solutions submits this bid for the supply of desktop computers.",
        "About the company": "We supply IT hardware and have been in business for 4 years.",
        "Understanding of the requirement": "The corporation needs desktop computers installed and supported.",
        "Relevant experience": "- Supply of 40 desktop computers for Sample Municipal School Board (2025), Rs 24,00,000.",
        "Eligibility and compliance": "We will confirm each criterion and support it with documents.",
        "Documents we will submit": "- GST certificate\n- PAN card\nOther certificates will be arranged before submission.",
        "Commercial and delivery commitments": "Our price and delivery period will be stated in the financial bid.",
        "Closing": "We thank the corporation for the opportunity.",
    }
    bodies.update(overrides)
    return json.dumps({"sections": [{"heading": h, "body": bodies[h], "needs_confirmation": False}
                                    for h in SECTION_NAMES]})


def _by_heading(sections):
    return {s.heading: s for s in sections}


def test_facts_contain_profile_tender_and_statuses(result, profile, matched):
    facts = build_facts(result, matched, profile)
    assert "Shree Tech Solutions" in facts
    assert "Rs 42,00,000" in facts          # profile turnover, Indian grouping
    assert "POSSIBLE GAP" in facts          # the turnover gap reaches the model
    assert "GST registration certificate: company holds it" in facts
    prompt = build_prompt(facts)
    assert all(name in prompt for name in SECTION_NAMES)
    assert "Never invent" in prompt and prompt.rstrip().endswith(facts.rstrip())


def test_good_draft_is_ai_and_clean_where_it_should_be(result, profile, matched):
    sections, source, note = generate_proposal(result, matched, profile, lambda p: _draft())
    assert source == "ai" and note == ""
    by = _by_heading(sections)
    assert not by["Cover note"].needs_confirmation
    assert not by["About the company"].needs_confirmation       # "4 years" is in the profile
    assert not by["Relevant experience"].needs_confirmation     # Rs 24,00,000 is in the profile


def test_invented_number_is_flagged_not_hidden(result, profile, matched):
    sections, _, _ = generate_proposal(result, matched, profile, lambda p: _draft(**{
        "About the company": "We have been in business for 17 years and employ 85 people."}))
    s = _by_heading(sections)["About the company"]
    assert s.needs_confirmation
    assert "17 years" in s.body                              # the text is kept
    note = s.body.splitlines()[-1]
    assert "Needs confirmation" in note and "17" in note and "85" in note


def test_list_markers_and_placeholders_are_not_treated_as_invented_numbers(result, profile, matched):
    sections, _, _ = generate_proposal(result, matched, profile, lambda p: _draft(**{
        "Relevant experience": "1. Supply of 40 desktop computers (2025).\n2. [Add: warranty period of 36 months]"}))
    s = _by_heading(sections)["Relevant experience"]
    assert "Needs confirmation:" not in s.body              # no fake "1", "2" or "36" complaints
    assert s.needs_confirmation                               # but a placeholder always needs the person


def test_possible_gap_blocks_a_full_compliance_claim(result, profile, matched):
    assert any(r.status == Status.potential_gap for r in matched)
    sections, _, _ = generate_proposal(result, matched, profile, lambda p: _draft(**{
        "Eligibility and compliance": "We are fully compliant with all eligibility criteria."}))
    s = _by_heading(sections)["Eligibility and compliance"]
    assert s.needs_confirmation and "possible eligibility gap" in s.body


def test_commercial_section_always_needs_confirmation(result, profile, matched):
    sections, _, _ = generate_proposal(result, matched, profile, lambda p: _draft())
    assert _by_heading(sections)["Commercial and delivery commitments"].needs_confirmation


@pytest.mark.parametrize("reply", ["sorry, I cannot do that", '{"sections": []}',
                                   '{"sections": [{"heading": "Only one", "body": "x"}]}', "{not json"])
def test_unusable_reply_falls_back_to_template(result, profile, matched, reply):
    sections, source, note = generate_proposal(result, matched, profile, lambda p: reply)
    assert source == "template" and len(sections) >= 4 and "template" in note


def test_one_bad_reply_is_retried(result, profile, matched):
    replies = iter(["sorry, something went wrong", _draft()])
    sections, source, _ = generate_proposal(result, matched, profile, lambda p: next(replies))
    assert source == "ai" and len(sections) == 8


def test_raw_line_breaks_in_the_reply_are_accepted(result, profile, matched):
    # a model that puts real line breaks inside the JSON strings (the "- " lists) used to break parsing
    reply = _draft().replace("\\n", "\n")
    assert "\n- GST" in reply or "\n" in reply
    sections, source, _ = generate_proposal(result, matched, profile, lambda p: reply)
    assert source == "ai"


def test_llm_error_falls_back_to_template(result, profile, matched):
    def boom(prompt):
        raise RuntimeError("Gemini overloaded")
    sections, source, note = generate_proposal(result, matched, profile, boom)
    assert source == "template" and sections[0].heading == "Cover note"


def build_facts_deadline_note():
    from app.proposal import build_facts as bf
    res = ExtractionResult.model_validate_json((ROOT / "sample" / "sample_requirements.json").read_text())
    pr = BusinessProfile.model_validate_json((ROOT / "data" / "shree_tech_profile.json").read_text())
    return bf(res, match_all(res, pr), pr)


def test_numbers_in_normalises_formats():
    assert numbers_in("Rs 55,084 and 5.00% in 15 December 2026") == {"55084", "5", "15", "2026"}
    assert numbers_in("Rs 20,00,000 or 2.5 lakh") == {"2000000", "2.5"}
    assert "12" not in numbers_in(build_facts_deadline_note())


def test_draft_storage_roundtrip_and_clearing(tmp_path, result):
    conn = init_db(str(tmp_path / "p.db"))
    conn.execute("INSERT INTO tenders(title,file_path) VALUES('t','x.pdf')")
    assert get_proposal_draft(conn, 1) is None
    secs = [ProposalSection(heading="Cover note", body="Hello", needs_confirmation=True)]
    save_proposal_draft(conn, 1, secs, "ai")
    saved = get_proposal_draft(conn, 1)
    assert saved["source"] == "ai" and saved["sections"][0]["body"] == "Hello"
    save_proposal_draft(conn, 1, secs, "ai")      # saving again replaces, never duplicates
    assert conn.execute("SELECT COUNT(*) c FROM proposal_drafts").fetchone()["c"] == 1
    # a new analysis makes the draft stale
    save_requirements(conn, 1, result.model_copy(deep=True))
    assert get_proposal_draft(conn, 1) is None
    save_proposal_draft(conn, 1, secs, "ai")
    clear_proposal_drafts(conn)                   # a changed profile does the same
    assert get_proposal_draft(conn, 1) is None
