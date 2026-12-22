"""The web API: local-only guard, a full demo run, review, tracker, files and settings."""
import time

from fastapi.testclient import TestClient

H = {"x-jobhunt": "1"}


def client():
    from jobhunt.api import app
    return TestClient(app, base_url="http://127.0.0.1")


def test_guards(home):
    from jobhunt.api import app
    assert TestClient(app, base_url="http://evil.example").get("/api/status").status_code == 403
    assert client().post("/api/runs", json={"demo": True}).status_code == 403      # no app header


def test_full_flow(home):
    c = client()
    run_id = c.post("/api/runs", json={"demo": True}, headers=H).json()["run_id"]
    for _ in range(100):
        if c.get(f"/api/runs/{run_id}").json()["status"] != "running":
            break
        time.sleep(0.1)
    [run] = c.get("/api/review").json()
    pkgs = run["packages"]
    first = pkgs[0]
    draft = first["drafts"][0]
    decisions = {p["job_id"]: {"action": "skip"} for p in pkgs}
    decisions[first["job_id"]] = {"action": "approve", "edits": {str(draft["id"]): {"body": "Edited note"}}}
    bad = {first["job_id"]: {"action": "maybe"}}
    assert c.post(f"/api/review/{run_id}", json={"decisions": bad}, headers=H).status_code == 400
    sm = c.post(f"/api/review/{run_id}", json={"decisions": decisions}, headers=H).json()
    assert sm["approved"] == 1 and sm["skipped"] == 2
    assert c.get("/api/review").json() == []

    jobs = {j["id"]: j for j in c.get("/api/jobs").json()}
    assert jobs[first["job_id"]]["status"] == "approved" and jobs[first["job_id"]]["has_resume"]
    r = c.get(f"/api/jobs/{first['job_id']}/resume")
    assert r.status_code == 200 and r.content[:2] == b"PK"           # a real .docx (zip) file
    files = c.get(f"/api/jobs/{first['job_id']}/files").json()
    assert "Edited note" in files["APPROVED_outreach.txt"] and files["drafts"][0]["body"] == "Edited note"
    assert c.post(f"/api/jobs/{first['job_id']}/status", json={"status": "applied"}, headers=H).json()["ok"]
    assert c.get("/api/jobs", params={"status": "applied"}).json()[0]["id"] == first["job_id"]


def test_settings_and_resume(home):
    c = client()
    s = c.get("/api/settings").json()
    assert s["sources"]["demo"] is True
    s["sources"]["greenhouse"] = ["acme"]
    s["limits"]["min_fit_score"] = 70
    out = c.put("/api/settings", json=s, headers=H).json()
    assert out["sources"]["greenhouse"] == ["acme"] and out["limits"]["min_fit_score"] == 70
    s["limits"]["min_fit_score"] = "high"
    assert c.put("/api/settings", json=s, headers=H).status_code == 400
    res = c.get("/api/resume").json()
    assert res["exists"] and res["info"]["experience"] == 1
    assert c.put("/api/resume", json={"yaml": "nope: ["}, headers=H).status_code == 400
