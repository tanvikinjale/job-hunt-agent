# Job Hunt Agent (LangGraph)

A daily AI agent that:

1. **Finds fresh openings** from official job-board APIs (Greenhouse, Lever, Ashby company boards, plus Adzuna search for India).
2. **Filters and scores** them against your master resume (fresher-friendly, location, recency, never-seen-before).
3. **Tailors an ATS-friendly resume** (.docx) for each good match, using only facts from your master resume.
4. **Checks it like an ATS would** and loops back to improve it if it left out keywords you actually have.
5. **Finds a recruiter contact** (Hunter.io, optional) and **drafts a short email + LinkedIn note**.
6. **Pauses for your approval.** Nothing is sent automatically. Approved emails go to your Gmail *Drafts* (optional) or a text file you send yourself.

```mermaid
graph TD
  A[fetch_jobs] --> B[filter_jobs] --> C[score_jobs] --> D[select_top]
  D -- one parallel branch per job --> E
  D -- nothing good today --> R
  subgraph E[process_job]
    K[extract_keywords] --> T[tailor] --> X[ats_check]
    X -- missing keywords you have --> T
    X --> F[find_contacts] --> O[draft_outreach] --> P[package]
  end
  E --> R[review: PAUSE for human approval] --> Z[finalize]
```

**What it shows (for your resume):** LangGraph state graph, parallel fan-out with `Send`, a sub-graph with a self-correcting loop,
human-in-the-loop with `interrupt` + resume, progress saved to SQLite (checkpointing), structured outputs (Pydantic),
tool calling (job APIs, Hunter, Gmail), a call budget, a model fallback, caching, and code-level guardrails against made-up resume content.

## Quick start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python -m jobhunt ui            # opens the web app at http://127.0.0.1:8765
```
Or double-click `Start Job Hunt Desk.bat`. In the app: tick **Include sample jobs**, press **Find new jobs**, then open **Review**.
Each job's resume (.docx), ATS report, job notes and drafts are also saved in `outputs/<date>/`.

### The web app

| Page | What it's for |
|---|---|
| **Today** | Start a search and watch it work live; counts; recent runs |
| **Review** | One job at a time: fit stamp, download the tailored resume, skill gaps, edit the email / LinkedIn note, then Approve or Pass |
| **Tracker** | Every job seen; change status (applied, interviewing, offer…); see each ATS report and the approved messages |
| **Master resume** | Edit the resume the agent works from |
| **Settings** | Job titles, locations, companies to watch, Adzuna, recruiter emails, limits, Gmail drafts |

The web app only works on your own computer (it listens on 127.0.0.1 and refuses requests from other websites).
You don't need Node.js to use it, because the built app is in `frontend/dist`. Only if you change the React code:
```powershell
cd frontend; npm install; npm run dev     # live-reloading page on http://localhost:5173 (keep `python -m jobhunt ui` running)
npm run build                             # rebuild frontend/dist when you're done
```

## Make it yours

1. **Your master resume:** copy `data/master_resume.example.yaml` to `data/master_resume.yaml` and fill in *everything*:
   all real skills, projects and results with real numbers. The agent only selects and rephrases what is here.
2. **Gemini key:** put `GEMINI_API_KEY` in `.env` (free from Google AI Studio). Without it, the agent uses simple
   keyword-based fallbacks, which work but give rougher results.
3. **What to search:** edit `config.yaml`, which has titles, excluded words, locations and how many days back to look.
4. **Where to search:**
   - Companies you like: open their careers page. If the address is `boards.greenhouse.io/NAME`, `jobs.lever.co/NAME`
     or `jobs.ashbyhq.com/NAME`, add `NAME` to that list in `config.yaml`. Build a watchlist of 20-50 companies.
   - Broad search: get a free Adzuna key (developer.adzuna.com), add `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` to `.env`,
     and set `adzuna.enabled: true`.
5. **Recruiter emails (optional):** a free Hunter.io key in `.env` (`HUNTER_API_KEY`), plus the company's website in
   `company_domains` in `config.yaml`. Without it, you get a LinkedIn note and a search link to find the recruiter yourself.
6. **Gmail drafts (optional):** see the steps at the top of `jobhunt/gmail.py`, then set `outreach.use_gmail_drafts: true`.
   It can only *create drafts*. It cannot send or read your email.

## Run it every day

```powershell
powershell -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1    # daily at 9:30 AM
```
The run pauses at the review step and waits. Open the web app (or run `python -m jobhunt review`) whenever you have 10 minutes.
Your laptop must be on at that time (Task Scheduler runs a missed task when the laptop next wakes).

## Commands

| Command | What it does |
|---|---|
| `python -m jobhunt ui` | Open the web app |
| `python -m jobhunt run [--demo]` | Find, score and tailor today's openings, then pause |
| `python -m jobhunt review` | Approve / edit / skip each package (`--approve-all`, `--skip-all`) |
| `python -m jobhunt status` | Counts by status, runs waiting, today's outreach |
| `python -m jobhunt export` | `outputs/tracker.csv` of every job seen |
| `python -m jobhunt applied <job_id>` | Mark a job as applied |
| `python -m jobhunt graph` | Print the workflow as a Mermaid diagram |
| `python -m pytest -q` | Run the tests (no internet or keys needed) |

## Rules this agent follows

- **No scraping LinkedIn, Naukri or Indeed.** It uses only official public APIs. Scraping breaks those sites' terms and can get your accounts banned.
- **Never invents resume content.** `jobhunt/resume.py` rejects any skill, tool, number or "X years" the AI adds that isn't in your
  master resume, and keeps the original sentence. Missing skills show up as "skill gaps" in the ATS report to learn, never to fake.
- **Humans decide.** Every message waits for your approval, emails are capped per day (`max_outreach_per_day`), and nothing is ever sent automatically.
- **Quality over volume.** A few well-matched, personal messages work much better than mass outreach, and mass cold email gets flagged as spam.

## Project layout

```
jobhunt/
  __main__.py      command line
  api.py           web API for the React app (localhost only)
  service.py       starts runs, live progress, review decisions (shared by CLI and web app)
  graph.py         the LangGraph workflow
  nodes/           discover.py, score.py, tailor.py, outreach.py, review.py
  sources/         greenhouse.py, lever.py, ashby.py, adzuna.py, demo.py
  resume.py        master resume, truth guard, plain-text render
  resume_docx.py   ATS-friendly Word file
  llm.py           Gemini: structured output, cache, fallback, call budget
  db.py            SQLite tracker
  gmail.py         optional Gmail drafts
frontend/          React + Vite + Tailwind web app (src/pages: Today, Review, Tracker, Resume, Settings)
data/              master resume, sample jobs, databases (personal files are git-ignored)
outputs/           one folder per day, one sub-folder per job
tests/
```
