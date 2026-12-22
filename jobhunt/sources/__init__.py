"""Job sources. All of them are official, public job-board APIs (no scraping, no login).

- greenhouse / lever / ashby: you list company board names in config.yaml (a "watchlist").
  Many startups and tech companies host their careers page on one of these.
- adzuna: a job search API that covers India (needs a free app id + key).
- demo: sample jobs from data/sample_jobs.json, for trying the agent without any keys.
"""
import httpx

from ..config import get_settings
from . import adzuna, ashby, demo, greenhouse, lever

USER_AGENT = "job-hunt-agent/0.1 (personal job search)"


def fetch_all(client: httpx.Client | None = None):
    """Returns (jobs, errors). One broken company or source never stops the others."""
    s = get_settings()
    src = s.config["sources"]
    domains = {k.lower(): v for k, v in (s.config.get("company_domains") or {}).items()}
    own = client is None
    client = client or httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    jobs, errors = [], []
    try:
        if src.get("demo"):
            jobs += demo.fetch(s.data_dir / "sample_jobs.json")
        for mod, boards in ((greenhouse, src.get("greenhouse")), (lever, src.get("lever")), (ashby, src.get("ashby"))):
            for board in boards or []:
                try:
                    jobs += mod.fetch(client, board)
                except Exception as e:
                    errors.append(f"{mod.__name__.split('.')[-1]}:{board}: {e}")
        az = src.get("adzuna") or {}
        if az.get("enabled"):
            if not (s.adzuna_app_id and s.adzuna_app_key):
                errors.append("adzuna: enabled in config.yaml but ADZUNA_APP_ID / ADZUNA_APP_KEY missing in .env")
            else:
                try:
                    jobs += adzuna.fetch(client, s.adzuna_app_id, s.adzuna_app_key, az,
                                         s.config["search"]["max_age_days"])
                except Exception as e:
                    errors.append(f"adzuna: {e}")
    finally:
        if own:
            client.close()
    for j in jobs:
        if not j.domain:
            j.domain = domains.get(j.company.lower())
    return jobs, errors
