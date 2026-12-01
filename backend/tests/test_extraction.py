import json
from pathlib import Path

import pytest

from app.extraction import build_prompt, extract_requirements, validate_extraction
from app.pdf_extract import extract_pages

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def pages():
    return extract_pages(str(ROOT / "sample" / "sample_tender.pdf"))


@pytest.fixture()
def raw():
    return json.loads((ROOT / "sample" / "sample_requirements.json").read_text())


def test_prompt_has_page_markers(pages):
    p = build_prompt(pages)
    assert "=== PAGE 1 ===" in p and "=== PAGE 5 ===" in p


def test_clean_extraction_passes(pages, raw):
    result, warnings = validate_extraction(raw, pages)
    assert len(result.requirements) == 11 and warnings == []


def test_invented_evidence_dropped(pages, raw):
    raw["requirements"].append({"category": "eligibility", "description": "ISO 9001 needed",
                                "evidence_page": 2, "evidence_text": "bidder must hold ISO 9001 certification"})
    result, warnings = validate_extraction(raw, pages)
    assert len(result.requirements) == 11
    assert any("evidence not in document" in w for w in warnings)


def test_wrong_page_is_corrected(pages, raw):
    raw["requirements"][3]["evidence_page"] = 4  # turnover quote is really on page 2
    result, warnings = validate_extraction(raw, pages)
    assert result.requirements[3].evidence_page == 2
    assert any("page corrected 4->2" in w for w in warnings)


def test_bad_schema_item_dropped(pages, raw):
    raw["requirements"].append({"category": "nonsense", "description": "x", "evidence_page": 1, "evidence_text": "whatever text"})
    result, warnings = validate_extraction(raw, pages)
    assert len(result.requirements) == 11 and any("schema" in w for w in warnings)


def test_llm_wrapper_handles_fenced_json_and_retries(pages, raw):
    calls = {"n": 0}

    def flaky(_prompt):
        calls["n"] += 1
        return "sorry, here you go" if calls["n"] == 1 else "```json\n" + json.dumps(raw) + "\n```"

    result, _ = extract_requirements(pages, flaky)
    assert calls["n"] == 2 and len(result.requirements) == 11


def test_llm_wrapper_gives_up(pages):
    with pytest.raises(RuntimeError):
        extract_requirements(pages, lambda _p: "not json", retries=1)
