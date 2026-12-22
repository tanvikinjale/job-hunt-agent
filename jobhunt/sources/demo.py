"""Demo source: made-up jobs from data/sample_jobs.json. `days_ago` keeps them looking fresh."""
import json
from datetime import datetime, timedelta, timezone

from ..models import Job


def fetch(path):
    items = json.loads(path.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    out = []
    for it in items:
        it = dict(it)
        days = it.pop("days_ago", 0)
        it["posted_at"] = (now - timedelta(days=days)).isoformat(timespec="seconds")
        out.append(Job(source="demo", **it))
    return out
