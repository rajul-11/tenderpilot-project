import json
from pathlib import Path

import pytest

from app import llm_gemini
from app.extraction import extract_requirements
from app.pdf_extract import extract_pages

ROOT = Path(__file__).resolve().parent.parent


class FakeResp:
    def __init__(self, status, payload=None, text=""):
        self.status_code, self._p, self.text = status, payload or {}, text or json.dumps(payload or {})

    def json(self):
        return self._p


def ok(text):
    return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm_gemini.time, "sleep", lambda s: None)


def test_missing_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(llm_gemini.GeminiError, match="GEMINI_API_KEY"):
        llm_gemini.generate("hi")


def test_success_and_request_shape(monkeypatch):
    seen = {}

    def post(url, headers, json, timeout):
        seen.update(url=url, headers=headers, body=json)
        return ok('{"a": 1}')

    monkeypatch.setattr(llm_gemini.requests, "post", post)
    monkeypatch.setenv("GEMINI_MODEL", "my-model")
    assert llm_gemini.generate("hello") == '{"a": 1}'
    assert seen["url"].endswith("/models/my-model:generateContent")
    assert seen["headers"]["x-goog-api-key"] == "test-key"
    assert "key=" not in seen["url"]  # key must not leak into URLs or logs
    assert seen["body"]["contents"][0]["parts"][0]["text"] == "hello"


def test_falls_back_when_json_config_rejected(monkeypatch):
    configs = []

    def post(url, headers, json, timeout):
        configs.append(json["generationConfig"])
        return FakeResp(400, text="bad field") if "responseMimeType" in json["generationConfig"] else ok("{}")

    monkeypatch.setattr(llm_gemini.requests, "post", post)
    assert llm_gemini.generate("x") == "{}"
    assert len(configs) == 2 and "responseMimeType" not in configs[1]


def test_retries_rate_limit_then_succeeds(monkeypatch):
    replies = iter([FakeResp(429, text="slow down"), ok("done")])
    monkeypatch.setattr(llm_gemini.requests, "post", lambda *a, **k: next(replies))
    assert llm_gemini.generate("x") == "done"


def test_bad_key_fails_fast(monkeypatch):
    calls = []
    monkeypatch.setattr(llm_gemini.requests, "post", lambda *a, **k: (calls.append(1), FakeResp(403, text="denied"))[1])
    with pytest.raises(llm_gemini.GeminiError, match="403"):
        llm_gemini.generate("x")
    assert len(calls) == 1


def test_falls_back_to_next_model_when_overloaded(monkeypatch):
    seen = []

    def post(url, headers, json, timeout):
        model = url.split("/models/")[1].split(":")[0]
        seen.append(model)
        return FakeResp(503, text="high demand") if model == "busy-model" else ok("fine")

    monkeypatch.setattr(llm_gemini.requests, "post", post)
    monkeypatch.setenv("GEMINI_MODEL", "busy-model, backup-model")
    assert llm_gemini.generate("x") == "fine"
    assert seen.count("busy-model") == llm_gemini.ATTEMPTS and seen[-1] == "backup-model"


def test_missing_model_moves_on(monkeypatch):
    def post(url, headers, json, timeout):
        return FakeResp(404, text="not found") if "ghost" in url else ok("fine")

    monkeypatch.setattr(llm_gemini.requests, "post", post)
    monkeypatch.setenv("GEMINI_MODEL", "ghost,real")
    assert llm_gemini.generate("x") == "fine"


def test_invalid_key_reported_as_400_stops_immediately(monkeypatch):
    calls = []

    def post(*a, **k):
        calls.append(1)
        return FakeResp(400, text='{"error": {"message": "API key not valid. Please pass a valid API key."}}')

    monkeypatch.setattr(llm_gemini.requests, "post", post)
    with pytest.raises(llm_gemini.GeminiError, match="rejected the API key"):
        llm_gemini.generate("x")
    assert len(calls) == 1


def test_all_models_overloaded_gives_clear_error(monkeypatch):
    monkeypatch.setattr(llm_gemini.requests, "post", lambda *a, **k: FakeResp(503, text="high demand"))
    monkeypatch.setenv("GEMINI_MODEL", "a,b")
    with pytest.raises(llm_gemini.GeminiError, match="All Gemini models failed"):
        llm_gemini.generate("x")


def test_timeout_falls_back_to_next_model(monkeypatch):
    seen = []

    def post(url, headers, json, timeout):
        model = url.split("/models/")[1].split(":")[0]
        seen.append(model)
        if model == "slow-model":
            raise llm_gemini.requests.exceptions.ReadTimeout("read timed out")
        return ok("fine")

    monkeypatch.setattr(llm_gemini.requests, "post", post)
    monkeypatch.setenv("GEMINI_MODEL", "slow-model,backup-model")
    assert llm_gemini.generate("x") == "fine"
    assert seen.count("slow-model") == llm_gemini.NET_ATTEMPTS and seen[-1] == "backup-model"


def test_all_timeouts_give_clear_error_not_a_crash(monkeypatch):
    def post(*a, **k):
        raise llm_gemini.requests.exceptions.ConnectionError("no network")

    monkeypatch.setattr(llm_gemini.requests, "post", post)
    monkeypatch.setenv("GEMINI_MODEL", "a,b")
    with pytest.raises(llm_gemini.GeminiError, match="All Gemini models failed"):
        llm_gemini.generate("x")


def test_blocked_prompt(monkeypatch):
    monkeypatch.setattr(llm_gemini.requests, "post",
                        lambda *a, **k: FakeResp(200, {"promptFeedback": {"blockReason": "SAFETY"}}))
    with pytest.raises(llm_gemini.GeminiError, match="SAFETY"):
        llm_gemini.generate("x")


def test_full_extraction_through_gemini(monkeypatch):
    raw = (ROOT / "sample" / "sample_requirements.json").read_text()
    monkeypatch.setattr(llm_gemini.requests, "post", lambda *a, **k: ok("```json\n" + raw + "\n```"))
    pages = extract_pages(str(ROOT / "sample" / "sample_tender.pdf"))
    result, warnings = extract_requirements(pages, llm_gemini.generate)
    assert len(result.requirements) == 11 and warnings == []
