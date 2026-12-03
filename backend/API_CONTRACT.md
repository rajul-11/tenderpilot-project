# TenderPilot API contract (backend to frontend)

All data is fictional demo data. Show this banner on every results screen:
**"Draft assistance only, not an official eligibility check."**

Files that go with this one:
- `schemas.py`: exact field names and types (source of truth)
- `sample_api_responses.json`: a real example response for every endpoint, for building with mock data
- `sample_requirements.json`: the raw extraction result for the sample tender

Base URL: `http://127.0.0.1:8000` (put it in one setting, e.g. `VITE_API_BASE`, so you can switch from mock data to the real API without touching components). CORS is open.

## Endpoints

| Method and path | Body | Returns |
|---|---|---|
| `GET /health` | - | `{ok, disclaimer}` |
| `POST /demo/load` | - | `{tender_id}`. Loads the demo profile and sample tender, already analyzed. Use for the "Try demo tender" button. |
| `POST /upload` | multipart `file` (PDF only) | `{tender_id, pages}` |
| `POST /analyze/{id}` | - (`?demo=true` skips the AI) | `{result, warnings}`. Can take 20 to 30 seconds, so show the progress stepper and set a long timeout. |
| `PUT /profile` | BusinessProfile | `{id}` |
| `GET /profile` | - | BusinessProfile (409 if none saved yet) |
| `POST /match/{id}` | - | `{requirements: [...], disclaimer}`. Needs `/analyze` and a profile first. |
| `GET /checklist/{id}` | - | `{items: [...], summary: {total, uploaded, missing, needs_review}}`. Saved, so statuses survive a refresh. Item: `{id, document, status, note, file_name}` with status `uploaded`, `missing` or `needs_review`. |
| `PATCH /checklist/{id}/items/{item_id}` | JSON `{status?, note?}` (send only what changes) | same as `GET /checklist/{id}`, updated |
| `POST /checklist/{id}/items/{item_id}/upload` | multipart `file` (PDF, PNG or JPG, max 10 MB) | same as `GET /checklist/{id}`. Sets the item to `uploaded`. The file's contents are not checked, so the note says to review it. |
| `GET /tasks/{id}` | - | `{tasks: [...], summary: {total, todo, in_progress, done, overdue, next_due}}`. Back-planned from the deadline on the first request, then saved. Task: `{id, title, priority, due_date, status}`, priority `high`/`medium`/`low`, status `todo`/`in_progress`/`done`, sorted by due date. |
| `PATCH /tasks/{id}/items/{task_id}` | JSON `{title?, priority?, due_date?, status?}` (send only what changes; `due_date` is `YYYY-MM-DD`) | same as `GET /tasks/{id}`, updated |
| `POST /tasks/{id}` | JSON `{title, priority?, due_date}` | same as `GET /tasks/{id}`, with the new task added (status `todo`) |
| `GET /proposal/{id}` | optional `?regenerate=true` | `{sections: [{heading, body, needs_confirmation}], source: "ai"\|"template", note?, disclaimer}` |
| `GET /tenders/{id}/pdf` | - | the PDF file. Open with `#page=N` for the evidence viewer. |
| `GET /tenders/{id}/pages` | - | `{pages: [text per page]}` (index 0 is page 1) |

Typical flow: `POST /upload` then `POST /analyze/{id}` then `PUT /profile` (once) then `POST /match/{id}` then checklist, tasks, proposal.
Note each endpoint wraps its data differently (`result`, `requirements`, `items`, `tasks`, `sections`), so unwrap per endpoint.

## Requirement (the main object)

```
id               number   database id (use it to link a card to its evidence page)
category         eligibility | turnover | experience | emd | documents | deadline | commercial | technical | other
description      short plain-language summary
evidence_page    number   1-based page in the PDF
evidence_text    string   exact passage from that page (contains line breaks: ignore whitespace when highlighting)
confidence       0 to 1   do not show this as a quality score
criterion        null or {type, value}   machine-checkable form, ignore for display
status           likely_meets | needs_verification | potential_gap | not_assessed
assessment_note  one-line reason, show it under the status chip
risk             none | watch | high   red-flag level (only commercial and EMD clauses get tagged)
risk_reason      plain-language reason, shown on the red-flag card (empty when risk is none)
tender_value     text, e.g. "Rs 50,00,000"   (only on numeric checks)
profile_value    text, e.g. "Rs 42,00,000"   (only on numeric checks)
```

Gap Radar: show `tender_value` next to `profile_value` for any requirement that has both.

## Status chips

| status | label | colour |
|---|---|---|
| `likely_meets` | Likely meets | green |
| `needs_verification` | Needs verification | amber |
| `potential_gap` | Potential gap | red |
| `not_assessed` | Not assessed | grey |

Never write "eligible" or "you will win". Use the wording above. No win percentage anywhere.

## Which card uses what

| Card | Data |
|---|---|
| Tender summary | `result.title`, `tender_ref`, `deadline`, `estimated_value`, `emd_amount` from `/analyze` |
| Eligibility | `/match` requirements with category eligibility, turnover or experience |
| Risks and red flags | `/match` requirements where `risk` is `high` (red) or `watch` (amber); show `risk_reason` and link to the evidence page |
| Documents required | `/checklist` items (`status`: uploaded, missing or needs_review) |
| Deadlines and plan | `/tasks` (priority high, medium or low; due_date) |
| Proposal editor | `/proposal` sections; show a yellow marker where `needs_confirmation` is true. The first call can take 10-30 s (Gemini writes it), later calls are instant. If `source` is `"template"`, Gemini was unavailable: show `note` and offer a retry (call again) |
| Evidence viewer | click a requirement, open `/tenders/{id}/pdf#page={evidence_page}` next to the card |

## Not available (do not build UI for these yet)

Chat with the tender, paste-text upload, plain-language summary text, Hinglish toggle.
