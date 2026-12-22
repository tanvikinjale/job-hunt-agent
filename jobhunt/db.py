"""Tracker database (SQLite): every job seen, its score, drafts and what you decided."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from .config import get_settings
from .utils import now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    source TEXT, company TEXT, title TEXT, location TEXT, url TEXT,
    posted_at TEXT, description TEXT, domain TEXT,
    first_seen TEXT, run_id TEXT,
    fit_score INTEGER, verdict TEXT, fit_reason TEXT,
    status TEXT DEFAULT 'new',   -- new | scored | skipped | saved | shortlisted | tailored | approved | rejected | applied
    resume_path TEXT, ats_coverage REAL, skill_gaps TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT REFERENCES jobs(id),
    name TEXT, position TEXT, email TEXT, source TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT REFERENCES jobs(id),
    run_id TEXT,
    channel TEXT,                -- email | linkedin
    to_name TEXT, to_email TEXT, subject TEXT, body TEXT,
    status TEXT DEFAULT 'pending',  -- pending | approved | rejected | gmail_draft | saved_to_outbox | over_daily_cap
    created_at TEXT, decided_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    started_at TEXT, finished_at TEXT,
    status TEXT,                 -- running | waiting_review | done | failed
    stats TEXT
);
CREATE TABLE IF NOT EXISTS llm_cache (key TEXT PRIMARY KEY, value TEXT);
"""


@contextmanager
def conn():
    path = get_settings().db_path
    fresh = not path.exists()
    c = sqlite3.connect(path, timeout=30)
    c.row_factory = sqlite3.Row
    if fresh:                      # database deleted or first start: create the tables
        c.executescript(SCHEMA)
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with conn() as c:
        c.executescript(SCHEMA)


def q(sql, params=()):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def x(sql, params=()):
    with conn() as c:
        return c.execute(sql, params).lastrowid


# ---------- jobs ----------
def seen_ids(ids):
    if not ids:
        return set()
    out = set()
    ids = list(ids)
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        rows = q(f"SELECT id FROM jobs WHERE id IN ({','.join('?' * len(chunk))})", chunk)
        out |= {r["id"] for r in rows}
    return out


def insert_job(job: dict, run_id: str):
    x("""INSERT OR IGNORE INTO jobs(id, source, company, title, location, url, posted_at, description, domain,
         first_seen, run_id, status, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?, 'new', ?)""",
      (job["id"], job["source"], job["company"], job["title"], job.get("location", ""), job.get("url", ""),
       job.get("posted_at"), job.get("description", ""), job.get("domain"), now_iso(), run_id, now_iso()))


STALE_RUN_HOURS = 2       # a run still "running" after this long was cut off (laptop shut down, window closed)
SAVED_JOB_DAYS = 14       # after this long, a saved opening has probably closed


def _hours_ago(hours) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")


def carry_over(limit: int, include_demo: bool = False) -> list:
    """Jobs an earlier run didn't finish: good matches saved for later, and jobs from a run that failed or was cut off."""
    x("UPDATE jobs SET status='skipped' WHERE status='saved' AND first_seen < ?", (_hours_ago(24 * SAVED_JOB_DAYS),))
    return q("""SELECT j.id, j.source, j.company, j.title, j.location, j.url, j.posted_at, j.description, j.domain
                FROM jobs j LEFT JOIN runs r ON r.id = j.run_id
                WHERE (j.status = 'saved' OR (j.status IN ('new','scored','shortlisted','tailored') AND j.first_seen >= ?
                       AND (r.status = 'failed' OR (r.status = 'running' AND r.started_at < ?))))
                  AND (? OR j.source != 'demo')
                ORDER BY j.fit_score DESC, j.first_seen DESC LIMIT ?""",
             (_hours_ago(24 * SAVED_JOB_DAYS), _hours_ago(STALE_RUN_HOURS), include_demo, limit))


def claim_job(job_id: str, run_id: str):
    """Move a carried-over job into this run, and drop unreviewed drafts left by the run that failed."""
    update_job(job_id, run_id=run_id, status="new")
    x("UPDATE drafts SET status='rejected', decided_at=? WHERE job_id=? AND status='pending'", (now_iso(), job_id))


def update_job(job_id: str, **fields):
    if not fields:
        return
    fields["updated_at"] = now_iso()
    cols = ", ".join(f"{k}=?" for k in fields)
    x(f"UPDATE jobs SET {cols} WHERE id=?", (*fields.values(), job_id))


# ---------- contacts & drafts ----------
def add_contact(job_id, c: dict):
    x("INSERT INTO contacts(job_id, name, position, email, source, created_at) VALUES(?,?,?,?,?,?)",
      (job_id, c.get("name"), c.get("position"), c.get("email"), c.get("source"), now_iso()))


def add_draft(job_id, run_id, d: dict) -> int:
    return x("""INSERT INTO drafts(job_id, run_id, channel, to_name, to_email, subject, body, status, created_at)
                VALUES(?,?,?,?,?,?,?, 'pending', ?)""",
             (job_id, run_id, d["channel"], d.get("to_name"), d.get("to_email"), d.get("subject"), d["body"], now_iso()))


def set_draft(draft_id, **fields):
    fields.setdefault("decided_at", now_iso())
    cols = ", ".join(f"{k}=?" for k in fields)
    x(f"UPDATE drafts SET {cols} WHERE id=?", (*fields.values(), draft_id))


def outreach_used_today() -> int:
    today = datetime.now(timezone.utc).date().isoformat()
    rows = q("""SELECT COUNT(*) n FROM drafts WHERE channel='email' AND status IN ('approved','gmail_draft','saved_to_outbox')
                AND substr(decided_at,1,10)=?""", (today,))
    return rows[0]["n"]


# ---------- runs ----------
def start_run(run_id):
    x("INSERT OR REPLACE INTO runs(id, started_at, status) VALUES(?,?, 'running')", (run_id, now_iso()))


def set_run(run_id, status, stats=None):
    fin = now_iso() if status in ("done", "failed") else None
    x("UPDATE runs SET status=?, stats=COALESCE(?, stats), finished_at=COALESCE(?, finished_at) WHERE id=?",
      (status, json.dumps(stats) if stats is not None else None, fin, run_id))


def runs_waiting():
    return q("SELECT * FROM runs WHERE status='waiting_review' ORDER BY started_at")


# ---------- LLM cache ----------
def cache_get(key):
    r = q("SELECT value FROM llm_cache WHERE key=?", (key,))
    return json.loads(r[0]["value"]) if r else None


def cache_set(key, value):
    x("INSERT OR REPLACE INTO llm_cache(key, value) VALUES(?,?)", (key, json.dumps(value)))
