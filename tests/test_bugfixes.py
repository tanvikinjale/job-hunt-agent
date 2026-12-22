"""One group of tests per bug that was found by reviewing the project, so none of them can come back."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from jobhunt import db, llm, service
from jobhunt.config import get_settings
from jobhunt.models import OutreachOut
from jobhunt.nodes import discover, outreach, review, score
from jobhunt.resume import apply_tailoring, load_master, local_tailor, to_text


def job(jid="t:1", **extra):
    return {"id": jid, "source": "test", "company": "Acme", "title": "Software Engineer", "location": "Mumbai",
            "url": "", "posted_at": None, "description": "Python", "domain": None, **extra}


def master():
    return load_master(get_settings().resume_path)


# ---------- 1. the truth guard only knew the job's own keywords ----------
def tailored_bullet(text):
    fake = {"summary": "", "skills": ["Python"], "projects": [],
            "experience": [{"entry_id": "e1", "bullets": [{"source_id": "e1.b2", "text": text}]}]}
    r, notes = apply_tailoring(master(), fake, ["Python"])       # the job itself only asks for Python
    return r["experience"][0]["bullets"][0], notes


@pytest.mark.parametrize("text", [
    "Deployed FastAPI services on Kubernetes with Terraform.",
    "Deployed FastAPI services on kubernetes.",
    "Developed FastAPI endpoints backed by Snowflake.",           # not in any skill list
    "DynamoDB tables powered the FastAPI endpoints.",             # first word of the sentence
    "Built microservices in Go.",
])
def test_guard_rejects_invented_skills_the_job_never_mentioned(home, text):
    bullet, notes = tailored_bullet(text)
    assert bullet.startswith("Developed FastAPI endpoints with PostgreSQL for reporting")    # the original
    assert notes


@pytest.mark.parametrize("text", [
    "Built FastAPI and PostgreSQL reporting endpoints. Added caching to go from 4s to 1.2s page loads.",
    "Built REST APIs with FastAPI, using CI/CD and an LLM.",
    "Designed Generative AI features on FastAPI.",
])
def test_guard_keeps_truthful_rewording(home, text):
    bullet, notes = tailored_bullet(text)
    assert bullet == text and not notes


def test_guard_never_rejects_your_own_words(home):
    _, notes = apply_tailoring(master(), local_tailor(master(), ["Python"]), ["Python"])
    assert notes == []


# ---------- 2. fresher jobs rejected because of how the years were written ----------
@pytest.mark.parametrize("text, ok", [
    ("0-2 years", True), ("0–2 years", True), ("0 — 2 yrs", True), ("0 to 2 years", True), ("up to 2 years", True),
    ("We are a 10 years old company. Freshers welcome", True), ("We grew 5x in the last 3 years", True),
    ("Freshers welcome, no experience needed", True),
    ("2 years", False), ("3+ years of experience", False), ("3–5 years", False), ("3 to 5 years", False),
])
def test_experience_filter(home, text, ok):
    assert score._local_fit(job(description=text), master()).experience_ok is ok


# ---------- 3. jobs lost when a run failed ----------
def find(run_id, jobs):
    db.start_run(run_id)
    return [j["id"] for j in discover.filter_jobs({"jobs": jobs, "run_id": run_id})["candidates"]]


def test_failed_run_is_retried_even_if_the_posting_is_gone(home):
    assert find("r1", [job()]) == ["t:1"]
    db.update_job("t:1", status="tailored")
    old = db.add_draft("t:1", "r1", {"channel": "linkedin", "body": "old"})
    db.set_run("r1", "failed")
    assert find("r2", []) == ["t:1"]
    assert db.q("SELECT status FROM drafts WHERE id=?", (old,))[0]["status"] == "rejected"
    db.set_run("r2", "waiting_review")
    assert find("r3", [job()]) == []                              # r2 has it now, so it isn't offered twice


def test_cut_off_run_is_retried_but_a_live_one_is_left_alone(home):
    find("r1", [job()])
    assert find("r2", [job()]) == []
    db.x("UPDATE runs SET started_at=? WHERE id='r1'", ((datetime.now(timezone.utc) - timedelta(hours=5)).isoformat(),))
    assert find("r3", [job()]) == ["t:1"]


def test_your_own_decisions_are_never_retried(home):
    find("r1", [job()])
    db.update_job("t:1", status="applied")
    db.set_run("r1", "failed")
    assert find("r2", [job()]) == []


def test_whole_workflow_recovers_after_a_crash(home, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(outreach.resume_docx, "write", lambda *a: 1 / 0)
        assert service.run("r1")["status"] == "failed"
    out = service.run("r2")
    assert out["status"] == "waiting_review" and out["packages"] == 3


# ---------- 4. good matches beyond the daily number were thrown away ----------
def test_extra_good_matches_come_back_next_run(home):
    get_settings().config["limits"]["max_tailored_per_run"] = 1
    db.start_run("r1")
    scored = []
    for jid, points in (("a", 95), ("b", 90), ("c", 20)):
        j = job(jid, title=f"Software Engineer {jid}", fit={"score": points, "verdict": "strong", "experience_ok": True})
        db.insert_job(j, "r1")
        db.update_job(jid, fit_score=points)
        scored.append(j)
    assert [j["id"] for j in score.select_top({"scored": scored})["selected"]] == ["a"]
    assert {r["id"]: r["status"] for r in db.q("SELECT id, status FROM jobs")} == {"a": "shortlisted", "b": "saved", "c": "skipped"}
    db.set_run("r1", "done")
    assert find("r2", []) == ["b"]


def test_old_saved_and_demo_jobs_do_not_come_back(home):
    for jid, src in (("old", "test"), ("demo:x", "demo")):
        db.insert_job(job(jid, source=src), "r1")
        db.update_job(jid, status="saved")
    db.x("UPDATE jobs SET first_seen='2020-01-01T00:00:00+00:00' WHERE id='old'")
    get_settings().config["sources"]["demo"] = False
    assert find("r2", []) == []
    assert db.q("SELECT status FROM jobs WHERE id='old'")[0]["status"] == "skipped"


# ---------- 5. approved emails over the daily limit vanished ----------
def test_email_over_the_daily_limit_is_kept_with_your_edits(home):
    get_settings().config["limits"]["max_outreach_per_day"] = 0
    db.start_run("r1")
    db.insert_job(job(), "r1")
    d = {"channel": "email", "to_name": "Asha", "to_email": "asha@example.com", "subject": "Hello", "body": "Old"}
    d["id"] = db.add_draft("t:1", "r1", d)
    pkg = {"job_id": "t:1", "drafts": [d], "folder": str(home), "resume_path": "", "linkedin_search": ""}
    out = review.finalize({"run_id": "r1", "packages": [pkg], "decisions": {
        "t:1": {"action": "approve", "edits": {str(d["id"]): {"body": "My edited email"}}}}})
    assert out["summary"]["over_cap"] == 1 and out["summary"]["outbox"] == 0
    text = (Path(home) / "APPROVED_outreach.txt").read_text(encoding="utf-8")
    assert "HELD BACK" in text and "My edited email" in text and "asha@example.com" in text
    assert db.outreach_used_today() == 0


# ---------- 6. phone and email were sent to the AI ----------
def test_ai_never_sees_your_contact_details(home, monkeypatch):
    prompts = []

    def fake(system, prompt, schema, temperature=0.2):
        prompts.append(prompt)
        return OutreachOut(email_subject="s", email_body="b", linkedin_note="n")

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "structured", fake)
    r, _ = apply_tailoring(master(), local_tailor(master(), ["Python"]), ["Python"])
    outreach.draft_outreach({"job": job(), "tailored": r})
    b = r["basics"]
    assert prompts and b["name"] in prompts[0] and "FastAPI" in prompts[0]
    for private in (b["phone"], b["email"]):
        assert private not in prompts[0]
        assert private in to_text(r)                              # still on the resume itself
