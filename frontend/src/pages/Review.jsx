import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Notice, PageHead, Pills, Stamp } from "../components/bits.jsx";

const pct = (x) => `${Math.round((x || 0) * 100)}%`;

function Draft({ d, edit, onEdit }) {
  const subject = edit?.subject ?? d.subject;
  const body = edit?.body ?? d.body;
  const isLinkedIn = d.channel === "linkedin";
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(isLinkedIn ? body : `Subject: ${subject}\n\n${body}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <div className="border-t border-rule pt-4">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="font-semibold">
          {isLinkedIn ? "LinkedIn note" : "Email"}
          {d.to_email && <span className="font-normal text-pencil"> to {d.to_name || ""} &lt;{d.to_email}&gt;</span>}
        </h4>
        <button className="text-sm text-pencil underline hover:text-ink" onClick={copy}>{copied ? "Copied" : "Copy"}</button>
      </div>
      {!isLinkedIn && (
        <input className="field mb-2" value={subject || ""} aria-label="Email subject"
          onChange={(e) => onEdit({ subject: e.target.value, body })} />
      )}
      <textarea className="field min-h-36 font-sans text-[14px] leading-relaxed" value={body} aria-label={`${d.channel} message`}
        maxLength={isLinkedIn ? 300 : undefined}
        onChange={(e) => onEdit(isLinkedIn ? { body: e.target.value } : { subject, body: e.target.value })} />
      {isLinkedIn && (
        <div className={`text-right text-xs ${body.length > 280 ? "text-stamp" : "text-pencil"}`}>{body.length}/280</div>
      )}
    </div>
  );
}

function Detail({ p, decision, setDecision }) {
  const edits = decision?.edits || {};
  const setEdit = (id, val) => setDecision({ ...decision, edits: { ...edits, [id]: val } });
  const hasEmail = p.drafts.some((d) => d.channel === "email");
  const resumeUrl = `/api/jobs/${encodeURIComponent(p.job_id)}/resume`;
  return (
    <article className="rounded border border-rule bg-sheet p-5 md:p-7">
      <div className="mb-5 flex items-start gap-5">
        <Stamp score={p.fit.score} />
        <div className="min-w-0">
          <h2 className="text-2xl font-extrabold leading-tight">{p.title}</h2>
          <p className="text-pencil">{p.company}{p.url && <> · <a className="underline" href={p.url} target="_blank" rel="noreferrer">Open job posting</a></>}</p>
          <p className="mt-2 max-w-prose">{p.fit.reason}</p>
        </div>
      </div>

      <div className="mb-6 grid gap-5 sm:grid-cols-2">
        <div>
          <h3 className="mb-1 font-semibold">Tailored resume</h3>
          <p className="mb-2 text-sm text-pencil">
            Covers {pct(p.ats.supported_coverage)} of the job's keywords that you have ({pct(p.ats.jd_coverage)} of all its keywords).
          </p>
          <a className="btn btn-quiet" href={resumeUrl}>Download .docx</a>
          {p.ats.issues?.length > 0 && <p className="mt-2 text-sm text-amber">{p.ats.issues.join("; ")}</p>}
        </div>
        <div>
          <h3 className="mb-1 font-semibold">Skills the job asks for that you don't list</h3>
          <p className="mb-2 text-sm text-pencil">Worth learning. They were never added to your resume.</p>
          <Pills items={p.ats.skill_gaps} tone="gap" />
        </div>
      </div>

      {p.guard_notes?.length > 0 && (
        <details className="mb-5 text-sm">
          <summary className="cursor-pointer text-pencil">The truth check changed {p.guard_notes.length} thing{p.guard_notes.length === 1 ? "" : "s"} the AI wrote</summary>
          <ul className="mt-2 list-disc pl-5 text-pencil">{p.guard_notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
        </details>
      )}

      <section className="space-y-4">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="font-semibold">Outreach drafts</h3>
          <a className="text-sm underline" href={p.linkedin_search} target="_blank" rel="noreferrer">Find a recruiter at {p.company} on LinkedIn</a>
        </div>
        {!hasEmail && <p className="text-sm text-pencil">No recruiter email found, so there's only a LinkedIn note. Add a Hunter.io key and the company's website in Settings to look up emails.</p>}
        <div className={`grid gap-6 ${p.drafts.length > 1 ? "xl:grid-cols-2" : ""}`}>
          {p.drafts.map((d) => (
            <Draft key={d.id} d={d} edit={edits[String(d.id)]} onEdit={(v) => setEdit(String(d.id), v)} />
          ))}
        </div>
      </section>

      <div className="mt-6 flex flex-wrap gap-2 border-t border-rule pt-5">
        <button className={`btn ${decision?.action === "approve" ? "!bg-go !border-go" : "btn-quiet"}`}
          aria-pressed={decision?.action === "approve"} onClick={() => setDecision({ ...decision, action: "approve" })}>
          {decision?.action === "approve" ? "✓ Approved" : "Approve"}
        </button>
        <button className={`btn ${decision?.action === "skip" ? "!bg-stamp !border-stamp" : "btn-quiet"}`}
          aria-pressed={decision?.action === "skip"} onClick={() => setDecision({ ...decision, action: "skip" })}>
          {decision?.action === "skip" ? "Passed on" : "Pass on this one"}
        </button>
      </div>
    </article>
  );
}

export default function Review() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["review"], queryFn: () => api("/api/review") });
  const [decisions, setDecisions] = useState({});
  const [current, setCurrent] = useState(null);
  const [result, setResult] = useState(null);

  const runs = data || [];
  const all = useMemo(() => runs.flatMap((r) => r.packages.map((p) => ({ ...p, run_id: r.run_id }))), [runs]);
  const selected = all.find((p) => p.job_id === current) || all[0];

  const submit = useMutation({
    mutationFn: (run) => {
      const ds = Object.fromEntries(run.packages.map((p) => [p.job_id, decisions[p.job_id]]));
      return api(`/api/review/${run.run_id}`, { method: "POST", json: { decisions: ds } });
    },
    onSuccess: (sm) => {
      setResult(sm);
      qc.invalidateQueries();
    },
  });

  const setDecision = (jobId, d) => {
    const next = { ...decisions, [jobId]: d };
    setDecisions(next);
    // When you approve or pass, jump to the next job you haven't decided yet
    if (d.action && d.action !== decisions[jobId]?.action) {
      const todo = all.find((p) => p.job_id !== jobId && !next[p.job_id]?.action);
      if (todo) setTimeout(() => setCurrent(todo.job_id), 250);
    }
  };

  return (
    <div>
      <PageHead title="Review" />
      {result && (
        <div className="mb-6">
          <Notice kind="ok">
            Saved: {result.approved} approved, {result.skipped} passed on.{" "}
            {result.gmail_drafts ? `${result.gmail_drafts} email(s) are in your Gmail Drafts. ` : ""}
            {result.outbox ? `${result.outbox} email(s) saved to APPROVED_outreach.txt in each job's folder. ` : ""}
            {result.over_cap ? `${result.over_cap} held back by your daily email limit, kept in APPROVED_outreach.txt for another day. ` : ""}
            Nothing was sent. Apply on each job link and send the messages yourself, then mark them “Applied” in the <Link className="underline" to="/tracker">Tracker</Link>.
          </Notice>
        </div>
      )}
      {error && <Notice kind="error">{error.message}</Notice>}
      {isLoading && <p className="text-pencil">Loading…</p>}
      {!isLoading && !all.length && !result && (
        <p className="text-pencil">Nothing to review. Start a search on <Link className="underline" to="/">Today</Link>.</p>
      )}

      {all.length > 0 && (
        <div className="grid gap-6 lg:grid-cols-[300px_1fr]">
          <div>
            {runs.map((run) => {
              const decided = run.packages.filter((p) => decisions[p.job_id]?.action).length;
              const approved = run.packages.filter((p) => decisions[p.job_id]?.action === "approve").length;
              return (
                <div key={run.run_id} className="mb-6">
                  <ul className="divide-y divide-rule border-y border-rule">
                    {run.packages.map((p) => {
                      const d = decisions[p.job_id]?.action;
                      const active = selected?.job_id === p.job_id;
                      return (
                        <li key={p.job_id}>
                          <button onClick={() => setCurrent(p.job_id)}
                            className={`flex w-full items-center gap-3 px-2 py-3 text-left ${active ? "bg-white" : "hover:bg-sheet"}`}>
                            <span className={`w-9 shrink-0 text-center font-display text-lg font-extrabold ${p.fit.score >= 80 ? "text-go" : p.fit.score >= 65 ? "text-amber" : "text-stamp"}`}>{p.fit.score}</span>
                            <span className="min-w-0 flex-1">
                              <span className="block truncate font-medium">{p.title}</span>
                              <span className="block truncate text-sm text-pencil">{p.company}</span>
                            </span>
                            <span className={`text-xs font-semibold ${d === "approve" ? "text-go" : d === "skip" ? "text-stamp" : "text-pencil"}`}>
                              {d === "approve" ? "Approve" : d === "skip" ? "Pass" : "To do"}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                  <div className="mt-3">
                    <p className="mb-2 text-sm text-pencil">{decided} of {run.packages.length} decided</p>
                    <button className="btn w-full justify-center" disabled={decided < run.packages.length || submit.isPending}
                      onClick={() => submit.mutate(run)}>
                      {submit.isPending ? "Saving…" : `Save decisions${approved ? ` (${approved} approved)` : ""}`}
                    </button>
                    {submit.error && <p className="mt-2 text-sm text-stamp">{submit.error.message}</p>}
                  </div>
                </div>
              );
            })}
          </div>
          {selected && (
            <Detail key={selected.job_id} p={selected} decision={decisions[selected.job_id]}
              setDecision={(d) => setDecision(selected.job_id, d)} />
          )}
        </div>
      )}
    </div>
  );
}
