"""SQLite storage. Tables follow the brief (section 3). No users table: one demo account."""
import json
import os
import sqlite3

DB_PATH = os.environ.get("TENDERPILOT_DB", "tenderpilot.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS business_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    sector TEXT,
    years_active REAL,
    turnover INTEGER,
    registrations TEXT,      -- JSON
    profile_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tenders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT,
    tender_ref TEXT,
    deadline TEXT,           -- ISO date
    file_path TEXT NOT NULL,
    pages_json TEXT,         -- list of page texts, index 0 = page 1
    extracted_json TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS requirements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tender_id INTEGER NOT NULL REFERENCES tenders(id) ON DELETE CASCADE,
    category TEXT,
    description TEXT,
    status TEXT DEFAULT 'not_assessed',
    evidence_page INTEGER,
    evidence_text TEXT,
    assessment_note TEXT,
    req_json TEXT NOT NULL   -- full Requirement JSON (criterion, confidence, ...)
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path TEXT NOT NULL,
    detected_type TEXT,
    extracted_json TEXT,
    review_status TEXT DEFAULT 'needs_review'
);
CREATE TABLE IF NOT EXISTS requirement_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    requirement_id INTEGER NOT NULL REFERENCES requirements(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    match_status TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tender_id INTEGER NOT NULL REFERENCES tenders(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    priority TEXT DEFAULT 'medium',
    due_date TEXT,
    status TEXT DEFAULT 'todo'
);
CREATE TABLE IF NOT EXISTS checklist_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tender_id INTEGER NOT NULL REFERENCES tenders(id) ON DELETE CASCADE,
    document TEXT NOT NULL,
    status TEXT DEFAULT 'missing',   -- uploaded | missing | needs_review
    note TEXT DEFAULT '',
    file_name TEXT,
    file_path TEXT
);
CREATE TABLE IF NOT EXISTS proposal_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tender_id INTEGER NOT NULL REFERENCES tenders(id) ON DELETE CASCADE,
    sections_json TEXT NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def connect(path: str | None = None) -> sqlite3.Connection:
    # check_same_thread=False: FastAPI runs sync endpoints in a thread pool. Fine for a
    # single-process hackathon demo; use one connection per request if this ever scales.
    conn = sqlite3.connect(path or DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def save_requirements(conn: sqlite3.Connection, tender_id: int, result) -> None:
    """Replace the tender's stored requirements and give each one its database id.

    Sets `r.id` on every requirement in `result` (in place) so the API can return stable ids,
    then stores the result JSON on the tender. Call this instead of inserting by hand.
    """
    conn.execute("DELETE FROM requirements WHERE tender_id=?", (tender_id,))
    # A new analysis can change the list of required documents, so the checklist is rebuilt
    # (and any statuses or uploads on it are cleared) the next time it is requested.
    conn.execute("DELETE FROM checklist_items WHERE tender_id=?", (tender_id,))
    conn.execute("DELETE FROM tasks WHERE tender_id=?", (tender_id,))  # the deadline may have changed
    conn.execute("DELETE FROM proposal_drafts WHERE tender_id=?", (tender_id,))  # draft was written from the old analysis
    for r in result.requirements:
        cur = conn.execute(
            "INSERT INTO requirements(tender_id,category,description,evidence_page,evidence_text,req_json)"
            " VALUES(?,?,?,?,?,?)",
            (tender_id, r.category.value, r.description, r.evidence_page, r.evidence_text, "{}"))
        r.id = cur.lastrowid
        conn.execute("UPDATE requirements SET req_json=? WHERE id=?", (r.model_dump_json(), r.id))
    conn.execute(
        "UPDATE tenders SET title=?, tender_ref=?, deadline=?, extracted_json=? WHERE id=?",
        (result.title, result.tender_ref, str(result.deadline) if result.deadline else None,
         result.model_dump_json(), tender_id))
    conn.commit()


def seed_checklist(conn: sqlite3.Connection, tender_id: int, items) -> None:
    """Store the first version of a tender's checklist (items are ChecklistItem models)."""
    for it in items:
        conn.execute("INSERT INTO checklist_items(tender_id,document,status,note) VALUES(?,?,?,?)",
                     (tender_id, it.document, it.status, it.note))
    conn.commit()


def get_checklist(conn: sqlite3.Connection, tender_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT id, document, status, note, file_name FROM checklist_items WHERE tender_id=? ORDER BY id",
        (tender_id,)).fetchall()
    return [dict(r) for r in rows]


def update_checklist_item(conn: sqlite3.Connection, tender_id: int, item_id: int, *,
                          status=None, note=None, file_name=None, file_path=None) -> bool:
    """Change only the fields that are given. False if the item is not on this tender."""
    row = conn.execute("SELECT id FROM checklist_items WHERE id=? AND tender_id=?",
                       (item_id, tender_id)).fetchone()
    if not row:
        return False
    for column, value in (("status", status), ("note", note),
                          ("file_name", file_name), ("file_path", file_path)):
        if value is not None:
            conn.execute(f"UPDATE checklist_items SET {column}=? WHERE id=?", (value, item_id))
    conn.commit()
    return True


def seed_tasks(conn: sqlite3.Connection, tender_id: int, tasks) -> None:
    """Store the first version of a tender's plan (tasks are Task models)."""
    for t in tasks:
        conn.execute("INSERT INTO tasks(tender_id,title,priority,due_date,status) VALUES(?,?,?,?,?)",
                     (tender_id, t.title, t.priority, t.due_date.isoformat(), t.status))
    conn.commit()


def get_tasks(conn: sqlite3.Connection, tender_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT id, title, priority, due_date, status FROM tasks WHERE tender_id=? ORDER BY due_date, id",
        (tender_id,)).fetchall()
    return [dict(r) for r in rows]


def add_task(conn: sqlite3.Connection, tender_id: int, title: str, priority: str, due_date: str) -> int:
    cur = conn.execute("INSERT INTO tasks(tender_id,title,priority,due_date,status) VALUES(?,?,?,?, 'todo')",
                       (tender_id, title, priority, due_date))
    conn.commit()
    return cur.lastrowid


def update_task(conn: sqlite3.Connection, tender_id: int, task_id: int, *,
                title=None, priority=None, due_date=None, status=None) -> bool:
    """Change only the fields that are given (due_date as an ISO string). False if not on this tender."""
    row = conn.execute("SELECT id FROM tasks WHERE id=? AND tender_id=?", (task_id, tender_id)).fetchone()
    if not row:
        return False
    for column, value in (("title", title), ("priority", priority),
                          ("due_date", due_date), ("status", status)):
        if value is not None:
            conn.execute(f"UPDATE tasks SET {column}=? WHERE id=?", (value, task_id))
    conn.commit()
    return True


def init_db(path: str | None = None) -> sqlite3.Connection:
    conn = connect(path)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def get_proposal_draft(conn: sqlite3.Connection, tender_id: int):
    """The saved AI draft as {"source": ..., "sections": [...]}, or None."""
    row = conn.execute("SELECT sections_json FROM proposal_drafts WHERE tender_id=? ORDER BY id DESC LIMIT 1",
                       (tender_id,)).fetchone()
    return json.loads(row["sections_json"]) if row else None


def save_proposal_draft(conn: sqlite3.Connection, tender_id: int, sections, source: str) -> None:
    conn.execute("DELETE FROM proposal_drafts WHERE tender_id=?", (tender_id,))
    payload = {"source": source, "sections": [s.model_dump() for s in sections]}
    conn.execute("INSERT INTO proposal_drafts(tender_id, sections_json) VALUES(?,?)", (tender_id, json.dumps(payload)))
    conn.commit()


def clear_proposal_drafts(conn: sqlite3.Connection) -> None:
    """The business profile changed, so every saved draft is out of date."""
    conn.execute("DELETE FROM proposal_drafts")
    conn.commit()
