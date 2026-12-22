"""Last steps: pause for your approval (human-in-the-loop), then act ONLY on what you approved."""
from datetime import datetime
from pathlib import Path

from langgraph.types import interrupt

from .. import db
from ..config import get_settings


def _digest(state):
    lines = [f"# Job hunt run {state['run_id']}\n", *[f"- {x}" for x in state.get("log") or []], ""]
    for p in state.get("packages") or []:
        lines.append(f"## {p['title']} at {p['company']}  (fit {p['fit']['score']}/100)")
        lines.append(f"- {p['fit']['reason']}\n- ATS: {p['ats']['supported_coverage']:.0%} of your matching skills covered"
                     f"; gaps: {', '.join(p['ats']['skill_gaps'][:8]) or 'none'}\n- Folder: {p['folder']}\n- Link: {p['url']}\n")
    if state.get("errors"):
        lines += ["## Problems", *[f"- {e}" for e in state["errors"]]]
    return "\n".join(lines)


def review(state):
    pkgs = state.get("packages") or []
    out_dir = get_settings().out_dir / datetime.now().strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"digest-{state['run_id']}.md").write_text(_digest(state), encoding="utf-8")
    if not pkgs:
        return {"decisions": {}}
    db.set_run(state["run_id"], "waiting_review")
    # The run stops here and is saved. `python -m jobhunt review` shows you the packages and resumes it
    # with your decisions: {job_id: {"action": "approve"|"skip", "edits": {draft_id: {"subject":..., "body":...}}}}
    decisions = interrupt({"run_id": state["run_id"], "packages": pkgs})
    return {"decisions": decisions or {}}


def finalize(state):
    s = get_settings()
    decisions = state.get("decisions") or {}
    cap_left = max(0, s.config["limits"]["max_outreach_per_day"] - db.outreach_used_today())
    use_gmail = s.config["outreach"]["use_gmail_drafts"]
    stats = {"approved": 0, "skipped": 0, "gmail_drafts": 0, "outbox": 0, "over_cap": 0}
    for p in state.get("packages") or []:
        d = decisions.get(p["job_id"], {"action": "skip"})
        if d.get("action") != "approve":
            stats["skipped"] += 1
            db.update_job(p["job_id"], status="rejected")
            for dr in p["drafts"]:
                db.set_draft(dr["id"], status="rejected")
            continue
        stats["approved"] += 1
        db.update_job(p["job_id"], status="approved")
        outbox = []
        for dr in p["drafts"]:
            dr = {**dr, **((d.get("edits") or {}).get(str(dr["id"])) or {})}
            db.set_draft(dr["id"], subject=dr.get("subject"), body=dr["body"], status="approved")
            if dr["channel"] == "email":
                if cap_left <= 0:
                    db.set_draft(dr["id"], status="over_daily_cap")
                    stats["over_cap"] += 1
                    outbox.append("HELD BACK: you reached today's email limit. Send this one yourself on another day.\n"
                                  f"EMAIL to {dr.get('to_name') or ''} <{dr['to_email']}>\nSubject: {dr['subject']}\n\n{dr['body']}\n")
                    continue
                cap_left -= 1
                if use_gmail:
                    try:
                        from .. import gmail
                        attach = p["resume_path"] if s.config["outreach"]["attach_resume"] else None
                        gmail.create_draft(dr["to_email"], dr["subject"], dr["body"], attach)
                        db.set_draft(dr["id"], status="gmail_draft")
                        stats["gmail_drafts"] += 1
                        continue
                    except Exception as e:
                        outbox.append(f"(Gmail draft failed: {e})")
                db.set_draft(dr["id"], status="saved_to_outbox")
                stats["outbox"] += 1
                outbox.append(f"EMAIL to {dr.get('to_name') or ''} <{dr['to_email']}>\nSubject: {dr['subject']}\n\n{dr['body']}\n")
            else:
                outbox.append(f"LINKEDIN NOTE (send yourself; find the person here: {p['linkedin_search']})\n\n{dr['body']}\n")
        if outbox:
            (Path(p["folder"]) / "APPROVED_outreach.txt").write_text(
                "\n\n-----\n\n".join(outbox), encoding="utf-8")
    db.set_run(state["run_id"], "done", stats)
    return {"summary": stats}
