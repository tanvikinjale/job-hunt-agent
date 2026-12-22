"""Greenhouse public Job Board API: https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"""
from ..models import Job
from ..utils import html_to_text, iso


def fetch(client, board: str):
    r = client.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", params={"content": "true"})
    r.raise_for_status()
    out = []
    for j in r.json().get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        out.append(Job(
            id=f"greenhouse:{board}:{j['id']}", source="greenhouse", company=board,
            title=j.get("title", ""), location=loc, url=j.get("absolute_url", ""),
            posted_at=iso(j.get("first_published") or j.get("updated_at")),
            description=html_to_text(j.get("content", "")), remote="remote" in loc.lower(),
        ))
    return out
