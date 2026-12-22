"""Command line:  python -m jobhunt <command>

  run [--demo]          find, score and tailor today's openings; pauses for your review
  review                approve / edit / skip the drafts from paused runs
  status                what's in the tracker
  export                write outputs/tracker.csv
  applied <job_id>      mark a job as applied
  graph                 print the workflow as a Mermaid diagram
"""
import argparse
import csv
import os
import subprocess
import sys
import tempfile
from datetime import datetime

from langgraph.types import Command

from . import db, llm
from .config import get_settings
from .graph import build_graph, open_app


def _cfg(run_id):
    return {"configurable": {"thread_id": run_id}, "recursion_limit": 60}


def _pending_payload(app, run_id):
    st = app.get_state(_cfg(run_id))
    for t in st.tasks:
        for it in t.interrupts:
            return it.value
    return None


def cmd_run(args):
    s = get_settings()
    if args.demo:
        s.config["sources"] = {**s.config["sources"], "demo": True}
    example = s.data_dir / "master_resume.example.yaml"
    if not s.resume_path.exists() and args.demo and example.exists():
        print("(demo) data/master_resume.yaml not found, using the example resume")
        s.config["master_resume"] = str(example)
    if not s.resume_path.exists():
        sys.exit(f"Master resume not found at {s.resume_path}. Copy data/master_resume.example.yaml there and fill it in.")
    db.init()
    llm.reset_budget(s.config["limits"]["max_llm_calls_per_run"])
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    db.start_run(run_id)
    print(f"Run {run_id}  (AI: {'Gemini ' + s.gemini_model if s.llm_enabled else 'off - using local fallbacks'})")
    app, conn = open_app()
    try:
        result = app.invoke({"run_id": run_id}, _cfg(run_id))
    except Exception:
        db.set_run(run_id, "failed")
        raise
    finally:
        conn.close()
    for line in result.get("log") or []:
        print(" -", line)
    for e in result.get("errors") or []:
        print(" ! ", e)
    if "__interrupt__" in result:
        pkgs = result["__interrupt__"][0].value["packages"]
        print(f"\n{len(pkgs)} application package(s) ready for review:")
        for p in pkgs:
            print(f"  [{p['fit']['score']:>3}] {p['title']} at {p['company']}  ->  {p['folder']}")
        print("\nNext: python -m jobhunt review")
    else:
        print("\nNothing new to review today.")
    print(f"AI calls used: {llm.calls_made()}")


def _edit_text(text):
    with tempfile.NamedTemporaryFile("w+", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(text)
        path = f.name
    editor = os.environ.get("EDITOR") or ("notepad" if os.name == "nt" else "nano")
    subprocess.call([editor, path])
    with open(path, encoding="utf-8") as f:
        out = f.read().strip()
    os.unlink(path)
    return out


def _ask_package(p):
    print("\n" + "=" * 72)
    print(f"{p['title']} at {p['company']}   fit {p['fit']['score']}/100 ({p['fit']['verdict']})")
    print(f"Why: {p['fit']['reason']}")
    print(f"Link: {p['url']}\nResume: {p['resume_path']}")
    print(f"ATS: {p['ats']['supported_coverage']:.0%} of your matching skills covered | "
          f"skill gaps: {', '.join(p['ats']['skill_gaps'][:8]) or 'none'}")
    for n in p.get("guard_notes") or []:
        print(f"  guard: {n}")
    for d in p["drafts"]:
        print(f"\n--- {d['channel']} draft #{d['id']}" + (f" to {d.get('to_name') or ''} <{d['to_email']}>" if d.get("to_email") else ""))
        if d.get("subject"):
            print(f"Subject: {d['subject']}")
        print(d["body"])
    if not any(d["channel"] == "email" for d in p["drafts"]):
        print(f"\n(No recruiter email found. Look one up: {p['linkedin_search']})")
    edits = {}
    while True:
        c = input("\n[a]pprove  [e]dit a draft  [s]kip  [l]ater (stop reviewing) > ").strip().lower()
        if c in ("a", "s", "l"):
            return {"a": "approve", "s": "skip", "l": "later"}[c], edits
        if c == "e":
            ids = [str(d["id"]) for d in p["drafts"]]
            which = input(f"Which draft id {ids}? ").strip()
            d = next((d for d in p["drafts"] if str(d["id"]) == which), None)
            if not d:
                continue
            new = _edit_text(f"{d.get('subject') or ''}\n---\n{d['body']}" if d.get("subject") else d["body"])
            if d.get("subject") and "\n---\n" in new:
                subj, body = new.split("\n---\n", 1)
                edits[which] = {"subject": subj.strip(), "body": body.strip()}
            else:
                edits[which] = {"body": new}
            print("Saved your edit.")


def cmd_review(args):
    db.init()
    waiting = db.runs_waiting()
    if not waiting:
        print("No runs waiting for review.")
        return
    app, conn = open_app()
    try:
        for run in waiting:
            payload = _pending_payload(app, run["id"])
            if not payload:
                db.set_run(run["id"], "done")
                continue
            print(f"\nRun {run['id']}: {len(payload['packages'])} package(s)")
            decisions = {}
            for p in payload["packages"]:
                if args.approve_all or args.skip_all:
                    decisions[p["job_id"]] = {"action": "approve" if args.approve_all else "skip"}
                    continue
                action, edits = _ask_package(p)
                if action == "later":
                    print("Stopped. This run stays paused; run `python -m jobhunt review` again later.")
                    return
                decisions[p["job_id"]] = {"action": action, "edits": edits}
            out = app.invoke(Command(resume=decisions), _cfg(run["id"]))
            sm = out.get("summary") or {}
            print(f"\nDone: {sm.get('approved', 0)} approved, {sm.get('skipped', 0)} skipped, "
                  f"{sm.get('gmail_drafts', 0)} Gmail drafts, {sm.get('outbox', 0)} saved to APPROVED_outreach.txt, "
                  f"{sm.get('over_cap', 0)} held back by the daily limit.")
            print("Nothing was sent. Send emails from Gmail / the outreach file yourself, and apply on the job link.")
    finally:
        conn.close()


def cmd_status(args):
    db.init()
    rows = db.q("SELECT status, COUNT(*) n FROM jobs GROUP BY status ORDER BY n DESC")
    print("Jobs by status:", ", ".join(f"{r['status']}={r['n']}" for r in rows) or "none yet")
    print("Runs waiting for review:", len(db.runs_waiting()))
    print("Outreach emails approved today:", db.outreach_used_today())
    recent = db.q("""SELECT id, company, title, fit_score, status FROM jobs WHERE status NOT IN ('new','skipped','scored')
                     ORDER BY updated_at DESC LIMIT 15""")
    for r in recent:
        print(f"  [{r['fit_score'] or '-':>3}] {r['status']:<11} {r['title']} at {r['company']}  ({r['id']})")


def cmd_export(args):
    db.init()
    rows = db.q("""SELECT company, title, location, url, posted_at, fit_score, verdict, status, ats_coverage, skill_gaps,
                   resume_path, first_seen, id FROM jobs ORDER BY first_seen DESC""")
    path = get_settings().out_dir / "tracker.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["company"])
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {path}")


def cmd_applied(args):
    db.init()
    db.update_job(args.job_id, status="applied")
    print("Marked as applied.")


def cmd_graph(args):
    print(build_graph().get_graph(xray=True).draw_mermaid())


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m jobhunt", description="Daily job hunt agent (LangGraph)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="find, score and tailor today's openings")
    r.add_argument("--demo", action="store_true", help="include sample jobs (no keys needed)")
    r.set_defaults(fn=cmd_run)
    rv = sub.add_parser("review", help="approve or skip prepared applications")
    rv.add_argument("--approve-all", action="store_true")
    rv.add_argument("--skip-all", action="store_true")
    rv.set_defaults(fn=cmd_review)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    sub.add_parser("export").set_defaults(fn=cmd_export)
    a = sub.add_parser("applied")
    a.add_argument("job_id")
    a.set_defaults(fn=cmd_applied)
    sub.add_parser("graph").set_defaults(fn=cmd_graph)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
