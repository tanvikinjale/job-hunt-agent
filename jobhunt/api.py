"""Web API for the React app. Start with:  python -m jobhunt ui   (listens on 127.0.0.1 only)."""
import json
from contextlib import asynccontextmanager
import shutil
from pathlib import Path
from typing import Optional

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, service
from .config import get_settings, read_config_file
from .resume import all_skills, load_master



@asynccontextmanager
async def lifespan(_app):
    db.init()
    yield


app = FastAPI(title="Job Hunt Agent", docs_url=None, redoc_url=None, lifespan=lifespan)
DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
JOB_STATUSES = ["new", "scored", "skipped", "saved", "shortlisted", "tailored", "approved", "rejected", "applied",
                "interviewing", "offer", "closed"]


@app.middleware("http")
async def local_only(request: Request, call_next):
    # This app has no login, so it must only be usable from your own browser on this computer.
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in LOCAL_HOSTS:
        return JSONResponse({"detail": "Local access only"}, status_code=403)
    # Block other websites from posting to this app: our React app always sends this header,
    # and browsers don't let other sites add custom headers without permission.
    if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("x-jobhunt") != "1":
            return JSONResponse({"detail": "Missing app header"}, status_code=403)
    resp = await call_next(request)
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------- overview ----------
@app.get("/api/status")
def status():
    s = get_settings()
    counts = {r["status"]: r["n"] for r in db.q("SELECT status, COUNT(*) n FROM jobs GROUP BY status")}
    live = next((p for p in service.PROGRESS.values() if p["status"] == "running"), None)
    src = s.config["sources"]
    return {
        "counts": counts,
        "total_jobs": sum(counts.values()),
        "waiting_runs": len(db.runs_waiting()),
        "waiting_packages": sum(len(r["packages"]) for r in service.pending()),
        "outreach_today": db.outreach_used_today(),
        "outreach_cap": s.config["limits"]["max_outreach_per_day"],
        "running": live,
        "ai": {"enabled": s.llm_enabled, "model": s.gemini_model},
        "keys": {"gemini": s.llm_enabled, "hunter": bool(s.hunter_api_key), "adzuna": bool(s.adzuna_app_id and s.adzuna_app_key)},
        "resume_ready": s.resume_path.exists(),
        "sources": {"watchlist": sum(len(src.get(k) or []) for k in ("greenhouse", "lever", "ashby")),
                    "adzuna": bool((src.get("adzuna") or {}).get("enabled")), "demo": bool(src.get("demo"))},
        "applied_week": db.q("""SELECT COUNT(*) n FROM jobs WHERE status IN ('applied','interviewing','offer')
                                AND updated_at >= datetime('now','-7 days')""")[0]["n"],
    }


# ---------- runs ----------
class RunIn(BaseModel):
    demo: bool = False


@app.post("/api/runs")
def start_run(body: RunIn):
    try:
        return {"run_id": service.start_background(body.demo)}
    except RuntimeError as e:
        raise HTTPException(409, str(e))


@app.get("/api/runs")
def list_runs():
    rows = db.q("SELECT * FROM runs ORDER BY started_at DESC LIMIT 30")
    for r in rows:
        r["stats"] = json.loads(r["stats"]) if r.get("stats") else None
    live = [p for p in service.PROGRESS.values() if p["status"] == "running" and p["run_id"] not in {r["id"] for r in rows}]
    return [{"id": p["run_id"], "status": "running", "started_at": None, "stats": None} for p in live] + rows


@app.get("/api/runs/{run_id}")
def run_progress(run_id: str):
    p = service.PROGRESS.get(run_id)
    if p:
        return p
    r = db.q("SELECT * FROM runs WHERE id=?", (run_id,))
    if not r:
        raise HTTPException(404, "Run not found")
    return {"run_id": run_id, "status": r[0]["status"], "events": [], "packages": 0, "errors": []}


# ---------- review ----------
@app.get("/api/review")
def review_list():
    return service.pending()


class ReviewIn(BaseModel):
    decisions: dict


@app.post("/api/review/{run_id}")
def review_submit(run_id: str, body: ReviewIn):
    for jid, d in body.decisions.items():
        if (d or {}).get("action") not in ("approve", "skip"):
            raise HTTPException(400, f"Every job needs approve or skip ({jid})")
    try:
        return service.submit(run_id, body.decisions)
    except ValueError as e:
        raise HTTPException(409, str(e))


# ---------- jobs tracker ----------
@app.get("/api/jobs")
def jobs(status: Optional[str] = None, q: Optional[str] = None, limit: int = 300):
    sql = """SELECT id, source, company, title, location, url, posted_at, first_seen, fit_score, verdict, fit_reason,
             status, ats_coverage, skill_gaps, resume_path, updated_at FROM jobs WHERE 1=1"""
    params = []
    if status:
        sql += " AND status=?"
        params.append(status)
    if q:
        sql += " AND (company LIKE ? OR title LIKE ? OR location LIKE ?)"
        params += [f"%{q}%"] * 3
    sql += " ORDER BY first_seen DESC, fit_score DESC LIMIT ?"
    params.append(min(limit, 1000))
    rows = db.q(sql, params)
    for r in rows:
        r["has_resume"] = bool(r.pop("resume_path"))
    return rows


class StatusIn(BaseModel):
    status: str


@app.post("/api/jobs/{job_id:path}/status")
def set_status(job_id: str, body: StatusIn):
    if body.status not in JOB_STATUSES:
        raise HTTPException(400, "Unknown status")
    if not db.q("SELECT 1 FROM jobs WHERE id=?", (job_id,)):
        raise HTTPException(404, "Job not found")
    db.update_job(job_id, status=body.status)
    return {"ok": True}


def _job_folder(job_id):
    r = db.q("SELECT resume_path FROM jobs WHERE id=?", (job_id,))
    if not r or not r[0]["resume_path"]:
        raise HTTPException(404, "No resume for this job yet")
    path = Path(r[0]["resume_path"]).resolve()
    if get_settings().out_dir.resolve() not in path.parents:   # only ever serve files from outputs/
        raise HTTPException(403, "Outside outputs folder")
    return path


@app.get("/api/jobs/{job_id:path}/resume")
def job_resume(job_id: str):
    path = _job_folder(job_id)
    if not path.exists():
        raise HTTPException(404, "Resume file was moved or deleted")
    return FileResponse(path, filename=path.name,
                        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@app.get("/api/jobs/{job_id:path}/files")
def job_files(job_id: str):
    folder = _job_folder(job_id).parent
    out = {}
    for name in ("job.md", "ats_report.md", "outreach.md", "APPROVED_outreach.txt", "resume.txt"):
        f = folder / name
        out[name] = f.read_text(encoding="utf-8") if f.exists() else None
    out["drafts"] = db.q("SELECT id, channel, to_name, to_email, subject, body, status FROM drafts WHERE job_id=? ORDER BY id",
                         (job_id,))
    return out


# ---------- settings ----------
EDITABLE = ("search", "sources", "limits", "outreach", "company_domains")


def _config_path():
    return get_settings().root / "config.yaml"


@app.get("/api/settings")
def get_config():
    c = read_config_file()
    return {k: c.get(k) for k in EDITABLE}


@app.put("/api/settings")
def put_config(body: dict):
    if service.is_running():
        raise HTTPException(409, "Wait for the current run to finish")
    new = {"master_resume": read_config_file().get("master_resume", "data/master_resume.yaml")}
    for k in EDITABLE:
        if k in body:
            new[k] = body[k]
    try:
        search, lim = new.get("search") or {}, new.get("limits") or {}
        assert isinstance(search.get("keywords", []), list) and isinstance(search.get("locations", []), list)
        for k, v in lim.items():
            assert isinstance(v, int) and v >= 0, f"{k} must be a whole number"
    except AssertionError as e:
        raise HTTPException(400, f"Invalid settings: {e}")
    p = _config_path()
    if p.exists():
        shutil.copy(p, p.with_suffix(".yaml.bak"))
    p.write_text("# Saved from the web app. Previous version: config.yaml.bak\n"
                 + yaml.safe_dump(new, sort_keys=False, allow_unicode=True), encoding="utf-8")
    get_settings.cache_clear()
    return get_config()


# ---------- master resume ----------
@app.get("/api/resume")
def get_resume():
    if not service.is_running():
        get_settings.cache_clear()
    s = get_settings()
    p = s.resume_path
    example = s.data_dir / "master_resume.example.yaml"
    text = p.read_text(encoding="utf-8") if p.exists() else (example.read_text(encoding="utf-8") if example.exists() else "")
    info = None
    if p.exists():
        try:
            m = load_master(p)
            info = {"name": (m.get("basics") or {}).get("name"), "skills": len(all_skills(m)),
                    "experience": len(m.get("experience") or []), "projects": len(m.get("projects") or [])}
        except Exception as e:
            info = {"error": str(e)}
    return {"exists": p.exists(), "path": str(p), "yaml": text, "info": info}


class ResumeIn(BaseModel):
    yaml: str


@app.put("/api/resume")
def put_resume(body: ResumeIn):
    try:
        data = yaml.safe_load(body.yaml)
        assert isinstance(data, dict) and (data.get("basics") or {}).get("name"), "basics.name is required"
    except Exception as e:
        raise HTTPException(400, f"Not valid: {e}")
    p = get_settings().resume_path
    if p.exists():
        shutil.copy(p, p.with_suffix(".yaml.bak"))
    p.write_text(body.yaml, encoding="utf-8")
    try:
        load_master(p)
    except Exception as e:
        raise HTTPException(400, f"Saved, but it has a problem: {e}")
    return get_resume()


# ---------- React app ----------
if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    index = DIST / "index.html"
    if not index.exists():
        return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm install && npm run build"}, 404)
    f = (DIST / path).resolve()
    if path and DIST.resolve() in f.parents and f.is_file():
        return FileResponse(f)
    return FileResponse(index)
