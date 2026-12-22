"""Adzuna job search API (covers India). Free key: https://developer.adzuna.com/
Note: Adzuna only returns a short snippet of each description, so scores are rougher for these jobs."""
from ..models import Job
from ..utils import html_to_text, iso


def fetch(client, app_id, app_key, cfg: dict, max_age_days: int):
    country = cfg.get("country", "in")
    out = []
    for query in cfg.get("queries") or []:
        for page in range(1, int(cfg.get("pages", 1)) + 1):
            params = {"app_id": app_id, "app_key": app_key, "what": query, "max_days_old": max_age_days,
                      "results_per_page": 50, "content-type": "application/json", "sort_by": "date"}
            if cfg.get("where"):
                params["where"] = cfg["where"]
            r = client.get(f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}", params=params)
            r.raise_for_status()
            for j in r.json().get("results", []):
                company = (j.get("company") or {}).get("display_name", "Unknown")
                loc = (j.get("location") or {}).get("display_name", "")
                out.append(Job(
                    id=f"adzuna:{j['id']}", source="adzuna", company=company, title=html_to_text(j.get("title", "")),
                    location=loc, url=j.get("redirect_url", ""), posted_at=iso(j.get("created")),
                    description=html_to_text(j.get("description", "")), remote="remote" in loc.lower(),
                ))
    return out
