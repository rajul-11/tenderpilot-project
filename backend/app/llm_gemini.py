"""Gemini client for extraction. Plain REST via `requests`, no SDK needed.

Setup (PowerShell):
    $env:GEMINI_API_KEY = "your-key"
    $env:GEMINI_MODEL = "model-a,model-b"   # optional; comma-separated, tried in order
Never put the key in code or commit it.

Resilience: overloaded (503), rate-limited (429) and server-error (500) replies are retried
with a growing pause, then the next model in the list is tried. A bad key stops immediately.
"""
from __future__ import annotations

import os
import time

import requests

BASE = "https://generativelanguage.googleapis.com/v1beta/models"
# Fallback order. gemini-3.8-flash and gemini-3.5-flash-lite were named in Google's own API
# replies; gemini-3.6-flash comes from the docs' model list and is unconfirmed (a 404 just
# skips it). Google retires models often: if all fail with 404, set GEMINI_MODEL to the
# exact IDs shown in AI Studio.
DEFAULT_MODELS = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"]

# Tried in order. 400 means this config is not accepted, so fall through to the next one.
# Our validator in extraction.py copes with prose or fenced JSON, so prompt-only is safe.
_CONFIGS = [
    {"responseMimeType": "application/json", "temperature": 0},
    {"temperature": 0},
]

ATTEMPTS = 4          # per model and config: pauses of 3s, 6s, 12s between tries
NET_ATTEMPTS = 2      # timeouts and dropped connections are slow, so retry them only once
RETRY_STATUS = (429, 500, 503)
NET_ERROR = 599       # our own status code for "no reply at all" (timeout, connection error)


class GeminiError(RuntimeError):
    pass


def _models() -> list[str]:
    raw = os.environ.get("GEMINI_MODEL", "")
    chosen = [m.strip() for m in raw.split(",") if m.strip()]
    return chosen or DEFAULT_MODELS


def _text_from(data: dict) -> str:
    cands = data.get("candidates") or []
    if not cands:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates returned")
        raise GeminiError(f"Gemini returned no answer ({reason})")
    parts = (cands[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts)
    if not text.strip():
        raise GeminiError(f"Gemini returned empty text (finishReason={cands[0].get('finishReason')})")
    return text


class _NoReply:
    """Stands in for a response when the request itself failed (timeout, connection error)."""

    def __init__(self, exc: Exception):
        self.status_code = NET_ERROR
        self.text = f"{type(exc).__name__}: no reply from Google"


def _post_with_retries(url: str, headers: dict, body: dict, timeout: int):
    net_failures = 0
    for attempt in range(ATTEMPTS):
        try:
            resp = requests.post(url, headers=headers, json=body, timeout=timeout)
        except requests.exceptions.RequestException as exc:
            net_failures += 1
            if net_failures >= NET_ATTEMPTS:
                return _NoReply(exc)
            time.sleep(3)
            continue
        if resp.status_code in RETRY_STATUS and attempt < ATTEMPTS - 1:
            time.sleep(3 * 2 ** attempt)
            continue
        return resp
    return _NoReply(RuntimeError("retries used up"))


def generate(prompt: str, timeout: int = 60) -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise GeminiError("GEMINI_API_KEY is not set")
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}

    errors: list[str] = []
    for model in _models():
        url = f"{BASE}/{model}:generateContent"
        for cfg in _CONFIGS:
            body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": cfg}
            resp = _post_with_retries(url, headers, body, timeout)
            if resp.status_code == 200:
                return _text_from(resp.json())

            detail = f"{model}: HTTP {resp.status_code}: {resp.text[:200]}"
            # Google reports an invalid key as 400. No model or config will fix a bad key.
            if resp.status_code in (401, 403) or "API key not valid" in resp.text:
                raise GeminiError(f"Gemini rejected the API key. {detail}")
            if resp.status_code == 400:
                errors.append(detail)
                continue  # this config is not accepted: try the next config
            errors.append(detail)
            break  # 404, or still overloaded after retries: move on to the next model

    raise GeminiError("All Gemini models failed. " + " | ".join(errors[-3:]))
