"""Lever public Postings API: https://api.lever.co/v0/postings/{company}?mode=json"""
from ..models import Job
from ..utils import html_to_text, iso


def fetch(client, company: str):
    r = client.get(f"https://api.lever.co/v0/postings/{company}", params={"mode": "json"})
    r.raise_for_status()
    out = []
    for j in r.json():
        cats = j.get("categories") or {}
        loc = cats.get("location") or ", ".join(cats.get("allLocations") or [])
        parts = [j.get("descriptionPlain") or ""]
        for lst in j.get("lists") or []:
            parts.append(lst.get("text", ""))
            parts.append(lst.get("content", ""))
        parts.append(j.get("additionalPlain") or "")
        out.append(Job(
            id=f"lever:{company}:{j['id']}", source="lever", company=company,
            title=j.get("text", ""), location=loc or "", url=j.get("hostedUrl", ""),
            posted_at=iso(j.get("createdAt")),
            description=html_to_text("\n".join(p for p in parts if p)),
            remote=(j.get("workplaceType") == "remote") or "remote" in (loc or "").lower(),
        ))
    return out
