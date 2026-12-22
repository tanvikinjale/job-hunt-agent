"""Step 1-2: find openings, then keep only fresh, relevant, never-seen-before ones."""
from datetime import datetime, timedelta, timezone

from .. import db, sources
from ..config import get_settings
from ..utils import contains_term, norm, parse_date


def fetch_jobs(state):
    jobs, errors = sources.fetch_all()
    return {"jobs": [j.model_dump() for j in jobs], "errors": errors,
            "log": [f"Fetched {len(jobs)} openings" + (f" ({len(errors)} source errors)" if errors else "")]}


def _title_ok(title, keywords, exclude):
    t = f" {title.lower()} "
    if any(x.lower() in t for x in exclude if x.strip()):
        return False
    return any(contains_term(title, k) for k in keywords)


def _location_ok(job, locations):
    if not locations:
        return True
    text = f"{job.get('location', '')} {'remote' if job.get('remote') else ''}"
    return any(contains_term(text, loc) for loc in locations)


def filter_jobs(state):
    s = get_settings()
    search, limits = s.config["search"], s.config["limits"]
    cutoff = datetime.now(timezone.utc) - timedelta(days=search["max_age_days"])
    # Unfinished jobs from earlier runs come first. They passed the filters before, so only the title is re-checked,
    # in case you changed your search. Their age doesn't matter: they were fresh when found.
    carried = [j for j in db.carry_over(limits["max_jobs_to_score"], include_demo=bool(s.config["sources"].get("demo")))
               if _title_ok(j["title"], search["keywords"], search["exclude_keywords"])]
    carried_ids = {j["id"] for j in carried}
    seen, keep, dropped = set(), [], {"duplicate": 0, "title": 0, "location": 0, "too_old": 0, "already_seen": 0}
    for j in state.get("jobs", []):
        if j["id"] in carried_ids:
            continue
        key = (norm(j["company"]), norm(j["title"]), norm(j.get("location", "")))
        if j["id"] in seen or key in seen:
            dropped["duplicate"] += 1
            continue
        seen |= {j["id"], key}
        if not _title_ok(j["title"], search["keywords"], search["exclude_keywords"]):
            dropped["title"] += 1
            continue
        if not _location_ok(j, search["locations"]):
            dropped["location"] += 1
            continue
        posted = parse_date(j.get("posted_at"))
        if posted and posted < cutoff:
            dropped["too_old"] += 1
            continue
        keep.append(j)

    already = db.seen_ids([j["id"] for j in keep])
    new = [j for j in keep if j["id"] not in already]
    dropped["already_seen"] = len(keep) - len(new)
    new.sort(key=lambda j: j.get("posted_at") or "", reverse=True)
    new = new[: limits["max_jobs_to_score"]]
    for j in new:
        db.insert_job(j, state["run_id"])
    for j in carried:
        db.claim_job(j["id"], state["run_id"])
    why = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in dropped.items() if v)
    log = [f"{len(new)} new matching openings" + (f" (skipped: {why})" if why else "")]
    if carried:
        log.append(f"{len(carried)} unfinished from earlier runs")
    return {"candidates": carried + new, "log": log}
