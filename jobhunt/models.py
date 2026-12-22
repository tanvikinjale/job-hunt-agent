"""Data shapes. The *Out classes are the structured outputs we ask Gemini to return."""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class Job(BaseModel):
    id: str                      # "<source>:<company>:<external id>"
    source: str
    company: str
    title: str
    location: str = ""
    url: str = ""
    posted_at: Optional[str] = None   # ISO date/time, if the board gives one
    description: str = ""
    domain: Optional[str] = None      # company website domain, used to find recruiter emails
    remote: bool = False


# ---------- structured outputs from the LLM ----------
class FitOut(BaseModel):
    score: int = Field(description="0-100: how well the candidate fits this job")
    verdict: Literal["strong", "maybe", "no"]
    matched_skills: List[str]
    missing_skills: List[str]
    experience_ok: bool = Field(description="False if the job clearly needs much more experience than the candidate has")
    reason: str = Field(description="One or two sentences")


class KeywordsOut(BaseModel):
    hard_skills: List[str] = Field(description="Technical skills, languages, frameworks, concepts named in the job")
    tools: List[str] = Field(description="Tools, platforms, cloud services named in the job")
    soft_skills: List[str]


class BulletOut(BaseModel):
    source_id: str = Field(description="The id of the original bullet this is based on, e.g. e1.b2")
    text: str


class EntryOut(BaseModel):
    entry_id: str = Field(description="The id of the experience or project, e.g. e1 or p2")
    bullets: List[BulletOut]


class TailoredOut(BaseModel):
    summary: str
    skills: List[str] = Field(description="Only skills that appear in the master resume, most relevant first")
    experience: List[EntryOut]
    projects: List[EntryOut]


class OutreachOut(BaseModel):
    email_subject: str
    email_body: str
    linkedin_note: str = Field(description="At most 280 characters")
