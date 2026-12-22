"""Ashby public Job Posting API: https://api.ashbyhq.com/posting-api/job-board/{board}"""
from ..models import Job
from ..utils import iso


def fetch(client, board: str):
    r = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{board}", params={"includeCompensation": "false"})
    r.raise_for_status()
    out = []
    for j in r.json().get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        loc = ", ".join(l for l in locs if l)
        out.append(Job(
            id=f"ashby:{board}:{j.get('id') or j.get('jobUrl')}", source="ashby", company=board,
            title=j.get("title", ""), location=loc, url=j.get("jobUrl", ""),
            posted_at=iso(j.get("publishedAt")), description=j.get("descriptionPlain", "") or "",
            remote=bool(j.get("isRemote")),
        ))
    return out
