"""One place that starts runs, tracks live progress and applies review decisions.
Used by both the command line (__main__.py) and the web app (api.py)."""
import threading
import traceback
from datetime import datetime

from langgraph.types import Command

from . import db, llm
from .config import get_settings
from .graph import open_app

_run_lock = threading.Lock()          # only one run at a time
PROGRESS: dict = {}                    # run_id -> live progress for the UI

STEP_LABELS = {
    "fetch_jobs": "Fetching openings", "filter_jobs": "Filtering", "score_jobs": "Scoring fit",
    "select_top": "Picking the best", "extract_keywords": "Reading job keywords", "tailor": "Tailoring resume",
    "ats_check": "ATS check", "find_contacts": "Finding recruiter", "draft_outreach": "Drafting outreach",
    "package": "Saving package", "review": "Waiting for your review", "finalize": "Finishing",
}


def cfg(run_id):
    return {"configurable": {"thread_id": run_id}, "recursion_limit": 60}


def prepare(demo: bool = False):
    """Apply demo mode and check the master resume exists. Returns an error message or None."""
    s = get_settings()
    s.config["sources"] = {**s.config["sources"], "demo": bool(demo) or bool(s.config["sources"].get("demo"))}
    example = s.data_dir / "master_resume.example.yaml"
    if not s.resume_path.exists() and demo and example.exists():
        s.config["master_resume"] = str(example)
    if not s.resume_path.exists():
        return f"Master resume not found at {s.resume_path}. Copy data/master_resume.example.yaml there and fill it in."
    return None


def is_running() -> bool:
    return _run_lock.locked()


def _event(run_id, text, kind="info"):
    p = PROGRESS[run_id]
    p["events"].append({"t": datetime.now().strftime("%H:%M:%S"), "text": text, "kind": kind})
    p["events"] = p["events"][-300:]


def run(run_id: str, demo: bool = False) -> dict:
    """Run the graph until it pauses for review (or ends). Blocking. Returns the progress record."""
    if not _run_lock.acquire(blocking=False):
        raise RuntimeError("A run is already in progress")
    try:
        PROGRESS[run_id] = {"run_id": run_id, "status": "running", "events": [], "packages": 0, "errors": []}
        get_settings.cache_clear()      # fresh settings every run, so demo mode never sticks
        err = prepare(demo)
        if err:
            PROGRESS[run_id]["status"] = "failed"
            _event(run_id, err, "error")
            return PROGRESS[run_id]
        s = get_settings()
        db.init()
        db.start_run(run_id)
        llm.reset_budget(s.config["limits"]["max_llm_calls_per_run"])
        _event(run_id, f"AI: {'Gemini ' + s.gemini_model if s.llm_enabled else 'off (using keyword fallbacks)'}")
        app, conn = open_app()
        try:
            for ns, update in app.stream({"run_id": run_id}, cfg(run_id), stream_mode="updates", subgraphs=True):
                for node, val in (update or {}).items():
                    if node == "__interrupt__":
                        continue
                    val = val or {}
                    for line in val.get("log") or []:
                        _event(run_id, line)
                    for e in val.get("errors") or []:
                        PROGRESS[run_id]["errors"].append(e)
                        _event(run_id, e, "error")
                    if node == "package":
                        for pkg in val.get("packages") or []:
                            PROGRESS[run_id]["packages"] += 1
                            _event(run_id, f"Ready: {pkg['title']} at {pkg['company']} (fit {pkg['fit']['score']})", "ok")
                    elif ns and node in ("tailor",):
                        _event(run_id, f"{STEP_LABELS[node]} (round {val.get('attempts', 1)})")
                    elif not ns and node in STEP_LABELS and node not in ("review",):
                        PROGRESS[run_id]["step"] = STEP_LABELS[node]
            waiting = bool(app.get_state(cfg(run_id)).next)
        finally:
            conn.close()
        PROGRESS[run_id]["status"] = "waiting_review" if waiting else "done"
        if not waiting:
            db.set_run(run_id, "done", {"packages": 0})
        _event(run_id, f"{PROGRESS[run_id]['packages']} package(s) ready for review" if waiting else "Nothing new to review",
               "ok")
        PROGRESS[run_id]["llm_calls"] = llm.calls_made()
        return PROGRESS[run_id]
    except Exception as e:
        db.set_run(run_id, "failed")
        PROGRESS[run_id]["status"] = "failed"
        _event(run_id, f"Run failed: {e}", "error")
        traceback.print_exc()
        return PROGRESS[run_id]
    finally:
        _run_lock.release()


def new_run_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def start_background(demo: bool = False) -> str:
    if is_running():
        raise RuntimeError("A run is already in progress")
    run_id = new_run_id()
    PROGRESS[run_id] = {"run_id": run_id, "status": "running", "events": [], "packages": 0, "errors": []}
    threading.Thread(target=run, args=(run_id, demo), daemon=True).start()
    return run_id


def pending() -> list:
    """Paused runs with their packages, oldest first."""
    db.init()
    out = []
    waiting = db.runs_waiting()
    if not waiting:
        return out
    app, conn = open_app()
    try:
        for r in waiting:
            st = app.get_state(cfg(r["id"]))
            payload = next((it.value for t in st.tasks for it in t.interrupts), None)
            if payload:
                out.append({"run_id": r["id"], "started_at": r["started_at"], "packages": payload["packages"]})
            else:
                db.set_run(r["id"], "done")
    finally:
        conn.close()
    return out


def submit(run_id: str, decisions: dict) -> dict:
    """Resume a paused run with your decisions. Returns the finalize summary."""
    app, conn = open_app()
    try:
        if not app.get_state(cfg(run_id)).next:
            raise ValueError("This run is not waiting for review")
        out = app.invoke(Command(resume=decisions), cfg(run_id))
        return out.get("summary") or {}
    finally:
        conn.close()
