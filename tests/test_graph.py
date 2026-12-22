"""Whole workflow: run -> pause for review -> resume with decisions."""
import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from jobhunt import db, llm
from jobhunt.config import get_settings
from jobhunt.graph import build_graph
from jobhunt.models import FitOut, KeywordsOut, OutreachOut, TailoredOut


def run_until_review(run_id="t1"):
    app = build_graph(SqliteSaver(sqlite3.connect(get_settings().checkpoint_path, check_same_thread=False)))
    cfg = {"configurable": {"thread_id": run_id}}
    db.start_run(run_id)
    return app, cfg, app.invoke({"run_id": run_id}, cfg)


def test_demo_run_without_ai(home):
    app, cfg, out = run_until_review()
    pkgs = out["__interrupt__"][0].value["packages"]
    titles = {p["company"] for p in pkgs}
    assert titles == {"Nimbus Labs", "Kirana Cloud", "PaisaPath"}      # senior / US / old / 4+ yrs filtered out
    assert db.runs_waiting()[0]["id"] == "t1"
    first = pkgs[0]
    decisions = {p["job_id"]: {"action": "approve" if p is first else "skip"} for p in pkgs}
    done = app.invoke(Command(resume=decisions), cfg)
    assert done["summary"]["approved"] == 1 and done["summary"]["skipped"] == 2
    statuses = {r["id"]: r["status"] for r in db.q("SELECT id, status FROM jobs")}
    assert statuses[first["job_id"]] == "approved"
    # a second run the same day finds nothing new (already seen)
    _, _, again = run_until_review("t2")
    assert "__interrupt__" not in again


def test_ai_path_loops_and_guards(home, monkeypatch):
    """Fake Gemini: first tailoring forgets a keyword and invents one; the ATS loop asks again."""
    calls = {"tailor": 0}

    def fake(system, prompt, schema, temperature=0.2):
        if schema is FitOut:
            return FitOut(score=80, verdict="strong", matched_skills=["Python"], missing_skills=[], experience_ok=True, reason="ok")
        if schema is KeywordsOut:
            return KeywordsOut(hard_skills=["Python", "Pytest", "Kafka"], tools=[], soft_skills=[])
        if schema is TailoredOut:
            calls["tailor"] += 1
            skills = ["Python", "Kafka"] + (["Pytest"] if calls["tailor"] > 1 else [])
            return TailoredOut(summary="Python engineer.", skills=skills, experience=[], projects=[])
        if schema is OutreachOut:
            return OutreachOut(email_subject="Hi", email_body="Hello", linkedin_note="x" * 400)

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "structured", fake)
    get_settings().config["limits"]["max_tailored_per_run"] = 1
    _, _, out = run_until_review()
    [p] = out["__interrupt__"][0].value["packages"]
    assert calls["tailor"] == 2                               # looped once to add the missing 'Pytest'
    assert "Kafka" in p["ats"]["skill_gaps"]                   # never faked, reported as a gap instead
    assert len(p["drafts"][-1]["body"]) <= 280                 # LinkedIn note limit enforced
    assert any("Kafka" in n for n in p["guard_notes"])
