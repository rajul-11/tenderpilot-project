# TenderPilot

**An AI assistant that reads a government tender PDF and tells a small business what it needs, whether it qualifies, and what to do next, with the page of the tender behind every answer.**

Small businesses lose bids because they miss a clause, a document or a deadline, and tender experts are expensive. TenderPilot turns a 12-to-100-page tender into a short, checkable action plan.

- Live demo: https://tenderpilot-project-32ef.vercel.app
- Backend API (interactive docs): `https://tenderpilot-api.onrender.com/docs`

> Draft assistance only, not an official eligibility check. The demo business ("Shree Tech Solutions") is fictional.

---

## What it does

| Step                    | What you get                                                                                                                                                                 |
| ----------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Upload** a tender PDF | Text is read page by page (English and bilingual GeM bid documents)                                                                                                          |
| **Requirements**        | Eligibility, turnover, experience, EMD, documents, deadline and commercial clauses, each with the **exact quote and page number**                                            |
| **Gap Radar**           | Your business profile is compared with each requirement: _likely meets_, _needs verification_, _potential gap_ (for example "turnover is Rs 8,00,000 below the requirement") |
| **Red flags**           | Risky clauses (late-delivery penalties, bid rejection, performance security) marked _watch_ or _high_ with a plain-language reason                                           |
| **Evidence viewer**     | Click _View evidence_ and the original PDF opens on the right page                                                                                                           |
| **Document checklist**  | Which documents you already hold and which are missing; editable, with file upload                                                                                           |
| **Deadlines and plan**  | Tasks back-planned from the bid deadline; mark them done or add your own                                                                                                     |
| **Proposal draft**      | An editable draft written from your profile and the tender only. Anything it cannot know is a `[Add: ...]` placeholder with a _needs confirmation_ marker                    |

## Why you can trust the output

- **Every requirement is checked against the document.** The AI must return a verbatim quote. The backend confirms the quote really appears on the stated page (ignoring line-break noise). Wrong page: corrected. Quote not in the document: dropped.
- **Matching is plain code, not AI.** Turnover, years of experience, project value and deadlines are compared with deterministic rules, so the same inputs always give the same answer.
- **The proposal is guard-railed.** Numbers that are not in the profile or the tender, placeholders, and compliance claims despite a possible gap all trigger a _needs confirmation_ marker. If the AI is unavailable, a basic template is shown instead of an error.
- **No legal claims.** Every screen carries the disclaimer, and uncertain items are never marked as passed.

## How it works

```
React + Vite (Vercel)  ──HTTPS──▶  FastAPI (Render)  ──▶  Gemini API
                                      │
                                      ├─ PyMuPDF / pdfplumber: page text
                                      ├─ evidence check: quote must be on the page
                                      ├─ matching + red-flag rules (Python)
                                      └─ SQLite: profile, requirements, checklist, tasks, drafts
```

Main endpoints: `POST /upload`, `POST /analyze/{id}`, `PUT /profile`, `POST /match/{id}`, `GET /checklist/{id}`, `GET /tasks/{id}`, `GET /proposal/{id}`, `POST /demo/load`. Full contract: [`backend/API_CONTRACT.md`](backend/API_CONTRACT.md).

## Run it locally

**Backend** (Python 3.12):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:GEMINI_API_KEY = "your-key"     # never commit this
uvicorn app.main:app --reload         # http://127.0.0.1:8000/docs
python -m pytest -q                   # unit tests, no key needed
```

Open `/docs` and run `POST /demo/load` to try everything without a key (`/analyze/{id}?demo=true` uses saved sample data).

**Frontend** (from the repository root):

```powershell
npm install
# .env.local
#   VITE_API_BASE=http://127.0.0.1:8000
#   VITE_USE_MOCK=false
npm run dev
```

## Known limits (honest list)

- Free hosting: the backend sleeps after idle time (first request can take about a minute) and its database resets on restart. Start a demo from _Try demo tender_.
- Scanned (image-only) PDFs are not supported; the PDF needs selectable text.
- AI output varies between runs. The evidence check removes anything unsupported, but a run can miss a clause.
- Eligibility is compared only on turnover, years, project value and deadline; other criteria are shown as _needs verification_.

## Team

- **Backend and AI:** Utkarsh Sawant, GitHub utksaw (FastAPI backend: PDF reading, Gemini extraction, evidence check, matching and red flags, checklist, tasks, proposal generator, Render deployment)
- **Frontend:** Rahini Bauskar, GitHub rajul-11 (React + Vite app: upload, results with Gap Radar and evidence viewer, document checklist and task plan, proposal editor, Vercel deployment)
