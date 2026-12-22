import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Notice, PageHead } from "../components/bits.jsx";

function Fact({ value, label, to }) {
  const body = (
    <div className="py-1">
      <div className="font-display text-3xl font-extrabold">{value ?? "–"}</div>
      <div className="text-sm text-pencil">{label}</div>
    </div>
  );
  return to ? <Link to={to} className="hover:underline">{body}</Link> : body;
}

export default function Today({ status }) {
  const qc = useQueryClient();
  const [runId, setRunId] = useState(null);
  const [demo, setDemo] = useState(false);
  const liveId = runId || status?.running?.run_id;

  const progress = useQuery({
    queryKey: ["run", liveId],
    queryFn: () => api(`/api/runs/${liveId}`),
    enabled: !!liveId,
    refetchInterval: (q) => (q.state.data?.status === "running" ? 1000 : false),
  });
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => api("/api/runs") });

  const start = useMutation({
    mutationFn: () => api("/api/runs", { method: "POST", json: { demo } }),
    onSuccess: (d) => { setRunId(d.run_id); qc.invalidateQueries({ queryKey: ["status"] }); },
  });

  const p = progress.data;
  const running = p?.status === "running";
  useEffect(() => {
    if (p && p.status !== "running") {
      qc.invalidateQueries({ queryKey: ["status"] });
      qc.invalidateQueries({ queryKey: ["runs"] });
      qc.invalidateQueries({ queryKey: ["review"] });
    }
  }, [p?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  const noSources = status && !status.sources.watchlist && !status.sources.adzuna && !status.sources.demo;

  return (
    <div className="max-w-4xl">
      <PageHead title="Today">
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-2 text-sm text-pencil">
            <input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} />
            Include sample jobs
          </label>
          <button className="btn" disabled={running || start.isPending || !status?.resume_ready && !demo} onClick={() => start.mutate()}>
            {running ? "Searching…" : "Find new jobs"}
          </button>
        </div>
      </PageHead>

      <div className="mb-6 space-y-3">
        {status && !status.resume_ready && (
          <Notice kind="error">Add your master resume first: <Link className="underline" to="/resume">Master resume</Link>. (Sample jobs use an example resume.)</Notice>
        )}
        {noSources && (
          <Notice>No job sources yet. Add companies or turn on Adzuna in <Link className="underline" to="/settings">Settings</Link>, or tick “Include sample jobs” to try it out.</Notice>
        )}
        {start.error && <Notice kind="error">{start.error.message}</Notice>}
      </div>

      <section className="mb-10 grid grid-cols-2 gap-x-8 gap-y-4 border-b border-rule pb-8 sm:grid-cols-4">
        <Fact value={status?.waiting_packages} label="waiting for your review" to="/review" />
        <Fact value={(status?.counts?.approved || 0) + (status?.counts?.applied || 0)} label="approved or applied" to="/tracker" />
        <Fact value={`${status?.outreach_today ?? 0}/${status?.outreach_cap ?? 0}`} label="emails approved today" />
        <Fact value={status?.total_jobs} label="openings seen so far" to="/tracker" />
      </section>

      {liveId && p && (
        <section className="mb-10">
          <h2 className="mb-3 text-xl font-bold">
            {running ? `Working: ${p.step || "starting"}` : p.status === "waiting_review" ? "Done. Ready for review" : p.status === "failed" ? "Run failed" : "Done"}
          </h2>
          <ol className="max-h-80 overflow-auto rounded border border-rule bg-sheet px-4 py-3 text-sm">
            {p.events.map((e, i) => (
              <li key={i} className={`flex gap-3 py-0.5 ${e.kind === "error" ? "text-stamp" : e.kind === "ok" ? "text-go" : ""}`}>
                <span className="shrink-0 tabular-nums text-pencil">{e.t}</span>
                <span>{e.text}</span>
              </li>
            ))}
            {running && <li className="py-0.5 text-pencil">…</li>}
          </ol>
          {p.status === "waiting_review" && (
            <Link to="/review" className="btn mt-4">Review {p.packages} application{p.packages === 1 ? "" : "s"}</Link>
          )}
        </section>
      )}

      <section>
        <h2 className="mb-3 text-xl font-bold">Recent runs</h2>
        {runs.data?.length ? (
          <table className="w-full text-left text-sm">
            <thead className="text-pencil">
              <tr className="border-b border-rule"><th className="py-2 font-medium">Started</th><th className="font-medium">Status</th><th className="font-medium">Result</th></tr>
            </thead>
            <tbody>
              {runs.data.slice(0, 10).map((r) => (
                <tr key={r.id} className="border-b border-rule/60">
                  <td className="py-2 tabular-nums">{r.started_at ? new Date(r.started_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "now"}</td>
                  <td>{{ waiting_review: "Waiting for review", done: "Done", running: "Running", failed: "Failed" }[r.status] || r.status}</td>
                  <td className="text-pencil">
                    {r.stats && r.stats.approved !== undefined ? `${r.stats.approved} approved, ${r.stats.skipped} passed on` : r.status === "waiting_review" ? <Link className="underline" to="/review">Review now</Link> : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="text-pencil">No runs yet. Press “Find new jobs” to start. Your computer can also run it every morning (see the README).</p>
        )}
      </section>
    </div>
  );
}
