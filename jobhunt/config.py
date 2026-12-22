"""Settings: paths, API keys (.env) and search preferences (config.yaml)."""
import copy
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

DEFAULTS = {
    "master_resume": "data/master_resume.yaml",
    "search": {
        "keywords": ["software engineer", "software developer", "sde", "ai engineer", "ml engineer",
                     "backend", "frontend", "full stack", "fullstack", "react", "python developer",
                     "graduate", "fresher", "associate engineer", "trainee"],
        "exclude_keywords": ["senior", "sr.", "sr ", "lead", "principal", "staff", "manager", "director",
                             "head of", "architect", "vp ", "5+ years", "4+ years", "3+ years"],
        "locations": ["india", "mumbai", "pune", "bangalore", "bengaluru", "hyderabad", "chennai",
                      "gurgaon", "gurugram", "noida", "delhi", "remote"],
        "max_age_days": 3,
    },
    "sources": {
        "demo": False,
        "greenhouse": [],
        "lever": [],
        "ashby": [],
        "adzuna": {"enabled": False, "country": "in", "queries": ["software engineer fresher"],
                   "where": "", "pages": 1},
    },
    "company_domains": {},
    "limits": {
        "max_jobs_to_score": 25,
        "min_fit_score": 65,
        "max_tailored_per_run": 5,
        "max_revisions": 2,
        "max_outreach_per_day": 5,
        "max_llm_calls_per_run": 80,
    },
    "outreach": {"use_gmail_drafts": False, "attach_resume": True},
}


def _merge(base, extra):
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


@dataclass
class Settings:
    root: Path
    data_dir: Path
    out_dir: Path
    db_path: Path
    checkpoint_path: Path
    config: dict
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.6-flash"
    gemini_fallbacks: list = field(default_factory=list)
    hunter_api_key: str = ""
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""

    @property
    def llm_enabled(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def resume_path(self) -> Path:
        p = Path(self.config["master_resume"])
        return p if p.is_absolute() else self.root / p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    root = Path(os.getenv("JOBHUNT_HOME") or Path(__file__).resolve().parent.parent)
    load_dotenv(root / ".env")
    cfg_path = Path(os.getenv("JOBHUNT_CONFIG") or root / "config.yaml")
    user_cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    data_dir = root / "data"
    out_dir = root / "outputs"
    data_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        root=root,
        data_dir=data_dir,
        out_dir=out_dir,
        db_path=data_dir / "jobhunt.db",
        checkpoint_path=data_dir / "checkpoints.db",
        config=_merge(DEFAULTS, user_cfg),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.6-flash").strip(),
        gemini_fallbacks=[m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite").split(",") if m.strip()],
        hunter_api_key=os.getenv("HUNTER_API_KEY", "").strip(),
        adzuna_app_id=os.getenv("ADZUNA_APP_ID", "").strip(),
        adzuna_app_key=os.getenv("ADZUNA_APP_KEY", "").strip(),
    )


def read_config_file() -> dict:
    """config.yaml merged with defaults, read fresh from disk (ignores temporary changes like demo mode)."""
    s = get_settings()
    p = Path(os.getenv("JOBHUNT_CONFIG") or s.root / "config.yaml")
    user_cfg = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _merge(DEFAULTS, user_cfg or {})
