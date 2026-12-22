"""The truth guard: tailoring can reorder and rephrase, but never invent skills or numbers."""
from jobhunt.config import get_settings
from jobhunt.resume import apply_tailoring, load_master


def test_rejects_invented_skills_numbers_and_years(home):
    m = load_master(get_settings().resume_path)
    fake = {
        "summary": "Engineer with 3 years of experience in Kubernetes.",
        "skills": ["Kubernetes", "Python", "React"],
        "experience": [{"entry_id": "e1", "bullets": [
            {"source_id": "e1.b1", "text": "Built 12 React dashboard pages used by 500 users."},       # new numbers
            {"source_id": "e1.b2", "text": "Built FastAPI services on Kubernetes with PostgreSQL."},    # new skill
            {"source_id": "e1.b4", "text": "Set up CI/CD with GitHub Actions running Pytest unit tests on every pull request."},  # ok: supported
            {"source_id": "zz.b9", "text": "Led a team of 10."},                                       # not a real bullet
        ]}],
        "projects": [{"entry_id": "p1", "bullets": [{"source_id": "p1.b1", "text": "Ranked 200+ resumes per job using embeddings and an LLM review."}]}],
    }
    r, notes = apply_tailoring(m, fake, ["Kubernetes", "CI/CD", "React"])
    skills = [s for _, items in r["skills"] for s in items]
    assert "Kubernetes" not in skills and skills[:2] == ["Python", "React"]
    assert "years" not in r["summary"]
    b = r["experience"][0]["bullets"]
    assert len(b) == 3
    assert "12" not in b[0] and "40+" in b[0]                # reverted to the original
    assert "Kubernetes" not in b[1]
    assert b[2].startswith("Set up CI/CD")                   # truthful rephrase kept
    assert "Ranked 200+" in r["projects"][0]["bullets"][0]
    assert any("Kubernetes" in n for n in notes)
