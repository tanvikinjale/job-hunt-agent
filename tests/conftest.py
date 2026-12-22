import shutil
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A throwaway project folder: demo jobs on, example resume, no API keys."""
    (tmp_path / "data").mkdir()
    shutil.copy(REPO / "data" / "sample_jobs.json", tmp_path / "data" / "sample_jobs.json")
    shutil.copy(REPO / "data" / "master_resume.example.yaml", tmp_path / "data" / "master_resume.yaml")
    (tmp_path / "config.yaml").write_text(yaml.safe_dump({"sources": {"demo": True}}))
    monkeypatch.setenv("JOBHUNT_HOME", str(tmp_path))
    monkeypatch.delenv("JOBHUNT_CONFIG", raising=False)
    for k in ("GEMINI_API_KEY", "HUNTER_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.setenv(k, "")
    from jobhunt.config import get_settings
    get_settings.cache_clear()
    from jobhunt import db
    db.init()
    yield tmp_path
    get_settings.cache_clear()
