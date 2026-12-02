# TenderPilot backend (Member B)

Fictional demo data only. Outputs are draft assistance, not an official eligibility check.
Frontend developers: start with **API_CONTRACT.md**.

## Run (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q                       # core logic: 37 tests

$env:GEMINI_API_KEY = "your-key"          # never commit the key
python -m uvicorn app.main:app --reload   # then open http://127.0.0.1:8000/docs
```

Without a Gemini key you can still try everything with demo mode:
`POST /demo/load` then `POST /match/{id}`.

Optional: `$env:GEMINI_MODEL = "model-a,model-b"` sets which models to try, in order
(overload and missing models fall through to the next one).

## Layout

| File | Purpose |
|---|---|
| `API_CONTRACT.md` | Endpoints, fields, status chips, which card uses what |
| `sample/sample_api_responses.json` | Real example response for every endpoint (mock data for the frontend) |
| `app/schemas.py` | JSON contracts (source of truth for field names) |
| `app/db.py` | SQLite tables; saving requirements and assigning ids |
| `app/pdf_extract.py` | Page-wise text (PyMuPDF, pdfplumber fallback) and the evidence check |
| `app/extraction.py` | AI prompt, JSON validation, drops requirements whose quote is not on the page |
| `app/llm_gemini.py` | Gemini client with retries and model fallback |
| `app/matching.py` | Matching, checklist, back-planned tasks, proposal skeleton |
| `app/main.py` | FastAPI endpoints |
| `sample/sample_tender.pdf` | Fictional 5-page tender |
| `data/shree_tech_profile.json` | Fictional profile (turnover below the requirement = the demo gap) |
| `docs/TenderPilot_Backend_Plan.xlsx` | Backend plan with hours and status |

## Status

- Tested (37 passing): schemas, DB, extraction and evidence check, Gemini client (with fake HTTP),
  matching, red-flag tagging, saved checklist, saved editable tasks, proposal, requirement ids.
- Run by hand on the sample tender: `/demo/load`, `/match`, and `/analyze` with Gemini.
- Not yet run by hand: the checklist PATCH and upload endpoints, and the tasks PATCH and POST endpoints.
- Not yet built: proposal via AI, AI checking of uploaded documents, deployment.
