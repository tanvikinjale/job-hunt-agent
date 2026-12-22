"""Small wrapper around Gemini: structured output, caching, model fallback and a call budget.

If there is no GEMINI_API_KEY, `available()` is False and every node uses its local (non-AI) fallback,
so the whole agent still runs.
"""
import hashlib
import json
import threading

from . import db
from .config import get_settings


class BudgetExceeded(Exception):
    pass


_client = None
_lock = threading.Lock()
_calls = {"n": 0, "limit": 80}


def available() -> bool:
    return get_settings().llm_enabled


def reset_budget(limit: int):
    with _lock:
        _calls["n"] = 0
        _calls["limit"] = limit


def calls_made() -> int:
    return _calls["n"]


def _gclient():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client(api_key=get_settings().gemini_api_key)
    return _client


def _is_quota(e) -> bool:
    s = str(e).lower()
    return "429" in s or "resource_exhausted" in s or "quota" in s


def structured(system: str, prompt: str, schema, temperature: float = 0.2):
    """Ask Gemini for JSON matching `schema` (a pydantic model). Returns a schema instance."""
    s = get_settings()
    models = [s.gemini_model, *s.gemini_fallbacks]
    key = hashlib.sha256(json.dumps([schema.__name__, system, prompt, temperature]).encode()).hexdigest()
    hit = db.cache_get(key)
    if hit is not None:
        return schema(**hit)

    with _lock:
        if _calls["n"] >= _calls["limit"]:
            raise BudgetExceeded(f"LLM call budget of {_calls['limit']} reached for this run")
        _calls["n"] += 1

    from google.genai import types
    cfg = types.GenerateContentConfig(system_instruction=system, temperature=temperature,
                                      response_mime_type="application/json", response_schema=schema)
    last = None
    for m in models:
        try:
            resp = _gclient().models.generate_content(model=m, contents=prompt, config=cfg)
            out = resp.parsed if isinstance(resp.parsed, schema) else schema(**json.loads(resp.text))
            db.cache_set(key, out.model_dump())
            return out
        except Exception as e:  # try the next model only when this one is out of quota
            last = e
            if not _is_quota(e):
                raise
    raise last
