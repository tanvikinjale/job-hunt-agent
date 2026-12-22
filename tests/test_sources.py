"""Each job board's response is parsed correctly (fake responses, no internet needed)."""
import httpx

from jobhunt.sources import adzuna, ashby, greenhouse, lever


def client(payload):
    return httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=payload)))


def test_greenhouse():
    p = {"jobs": [{"id": 11, "title": "Software Engineer", "updated_at": "2026-12-20T10:00:00-05:00",
                   "location": {"name": "Bengaluru, India"}, "absolute_url": "https://x/11",
                   "content": "&lt;p&gt;Build &lt;b&gt;React&lt;/b&gt; apps&lt;/p&gt;"}]}
    [j] = greenhouse.fetch(client(p), "acme")
    assert j.id == "greenhouse:acme:11" and j.location == "Bengaluru, India"
    assert "React" in j.description and "<" not in j.description
    assert j.posted_at.startswith("2026-12-20")


def test_lever():
    p = [{"id": "abc", "text": "Backend Engineer", "categories": {"location": "Remote - India"},
          "createdAt": 1766000000000, "hostedUrl": "https://jobs.lever.co/acme/abc",
          "descriptionPlain": "Python and FastAPI", "lists": [{"text": "Requirements", "content": "<li>SQL</li>"}]}]
    [j] = lever.fetch(client(p), "acme")
    assert j.title == "Backend Engineer" and j.remote and "SQL" in j.description and j.posted_at


def test_ashby_skips_unlisted():
    p = {"jobs": [{"id": "1", "title": "AI Engineer", "location": "Mumbai", "publishedAt": "2026-12-21T00:00:00Z",
                   "jobUrl": "https://jobs.ashbyhq.com/acme/1", "descriptionPlain": "LLMs", "isRemote": False},
                  {"id": "2", "title": "Hidden", "isListed": False}]}
    jobs = ashby.fetch(client(p), "acme")
    assert [j.title for j in jobs] == ["AI Engineer"]


def test_adzuna():
    p = {"results": [{"id": "9", "title": "<strong>React</strong> Developer", "company": {"display_name": "Acme"},
                      "location": {"display_name": "Pune"}, "created": "2026-12-21T08:00:00Z",
                      "redirect_url": "https://adzuna/9", "description": "React, Redux"}]}
    [j] = adzuna.fetch(client(p), "id", "key", {"queries": ["react"], "pages": 1}, 3)
    assert j.title == "React Developer" and j.company == "Acme"
