"""The LangGraph workflow.

Main graph (one run per day):
  fetch_jobs -> filter_jobs -> score_jobs -> select_top --(one branch per picked job)--> process_job
  -> review (PAUSES for your approval) -> finalize

process_job is a sub-graph that runs in parallel for each picked job:
  extract_keywords -> tailor -> ats_check --(missing keywords you have? loop back, max N)--> tailor
                                          \\-> find_contacts -> draft_outreach -> package
"""
import operator
import sqlite3
from typing import Annotated, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from .config import get_settings
from .nodes import discover, outreach, review, score, tailor


class RunState(TypedDict, total=False):
    run_id: str
    jobs: list
    candidates: list
    scored: list
    selected: list
    packages: Annotated[list, operator.add]   # each parallel job branch adds one package
    errors: Annotated[list, operator.add]
    log: Annotated[list, operator.add]
    decisions: dict
    summary: dict


class JobState(TypedDict, total=False):
    run_id: str
    job: dict
    keywords: dict
    tailored: dict
    tailor_notes: list
    ats: dict
    attempts: int
    contacts: list
    drafts: list
    packages: Annotated[list, operator.add]
    errors: Annotated[list, operator.add]


class JobOutput(TypedDict, total=False):
    """Only these keys flow back from a job branch to the main graph."""
    packages: Annotated[list, operator.add]
    errors: Annotated[list, operator.add]


def build_job_graph():
    g = StateGraph(JobState, output_schema=JobOutput)
    g.add_node("extract_keywords", tailor.extract_keywords)
    g.add_node("tailor", tailor.tailor)
    g.add_node("ats_check", tailor.ats_check)
    g.add_node("find_contacts", outreach.find_contacts)
    g.add_node("draft_outreach", outreach.draft_outreach)
    g.add_node("package", outreach.package)
    g.add_edge(START, "extract_keywords")
    g.add_edge("extract_keywords", "tailor")
    g.add_edge("tailor", "ats_check")
    g.add_conditional_edges("ats_check", tailor.after_ats, ["tailor", "find_contacts"])
    g.add_edge("find_contacts", "draft_outreach")
    g.add_edge("draft_outreach", "package")
    g.add_edge("package", END)
    return g.compile()


def build_graph(checkpointer=None):
    g = StateGraph(RunState)
    g.add_node("fetch_jobs", discover.fetch_jobs)
    g.add_node("filter_jobs", discover.filter_jobs)
    g.add_node("score_jobs", score.score_jobs)
    g.add_node("select_top", score.select_top)
    g.add_node("process_job", build_job_graph())
    g.add_node("review", review.review)
    g.add_node("finalize", review.finalize)
    g.add_edge(START, "fetch_jobs")
    g.add_edge("fetch_jobs", "filter_jobs")
    g.add_edge("filter_jobs", "score_jobs")
    g.add_edge("score_jobs", "select_top")
    g.add_conditional_edges("select_top", score.route_selected, ["process_job", "review"])
    g.add_edge("process_job", "review")
    g.add_edge("review", "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)


def open_app():
    """Graph with progress saved to data/checkpoints.db, so a paused run can be resumed later."""
    conn = sqlite3.connect(get_settings().checkpoint_path, check_same_thread=False)
    return build_graph(SqliteSaver(conn)), conn
