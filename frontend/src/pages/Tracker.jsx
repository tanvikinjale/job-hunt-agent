import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, fmtDate, STATUS_LABEL } from "../lib/api";
import { PageHead } from "../components/bits.jsx";

const CHANGEABLE = ["approved", "applied", "interviewing", "offer", "rejected", "closed"];
const FILTERS = [
  ["", "All"], ["tailored", "Ready to review"], ["approved", "Approved"], ["applied", "Applied"],
  ["interviewing", "Interviewing"], ["saved", "Saved for next run"], ["skipped", "Not a match"],
];

function JobFiles({ id }) {
  const { data, isLoading } = useQuery({ queryKey: ["files", id], queryFn: () => api(`/api/jobs/${encodeURIComponent(id)}/files`) });
  if (isLoading) return <p className="text-sm text-pencil">Loading…</p>;
  const plain = (t) => (t || "").replace(/\*\*/g, "").replace(/^#+ /gm, "");
  const text = plain(data?.["APPROVED_outreach.txt"] || data?.["outreach.md"]);
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div>
        <h4 className="mb-1 font-semibold">ATS report</h4>
        <pre className="whitespace-pre-wrap rounded border border-rule bg-white p-3 font-sans text-sm">{plain(data?.["ats_report.md"]) || "—"}</pre>
      </div>
      <div>
        <h4 className="mb-1 font-semibold">{data?.["APPROVED_outreach.txt"] ? "Approved messages" : "Drafts"}</h4>
        <pre className="whitespace-pre-wrap rounded border border-rule bg-white p-3 font-sans text-sm">{text || "—"}</pre>
      </div>
    </div>
  );
}

export default function Tracker() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(null);
  const { data = [], isLoading } = useQuery({
    queryKey: ["jobs", status, q],
    queryFn: () => api(`/api/jobs?${new URLSearchParams({ ...(status && { status }), ...(q && { q }) })}`),
  });
  const change = useMutation({
    mutationFn: ({ id, s }) => api(`/api/jobs/${encodeURIComponent(id)}/status`, { method: "POST", json: { status: s } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });

  return (
    <div>
      <PageHead title="Tracker">
        <input className="field max-w-64" placeholder="Search company or role" value={q} onChange={(e) => setQ(e.target.value)} />
      </PageHead>
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by status">
        {FILTERS.map(([v, label]) => (
          <button key={v} onClick={() => setStatus(v)} aria-pressed={status === v}
            className={`rounded border px-3 py-1 text-sm ${status === v ? "border-ink bg-ink text-white" : "border-rule hover:border-ink"}`}>
            {label}
          </button>
        ))}
      </div>
      {isLoading ? <p className="text-pencil">Loading…</p> : !data.length ? (
        <p className="text-pencil">No jobs here yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="text-pencil">
              <tr className="border-b border-rule">
                <th className="py-2 font-medium">Fit</th><th className="font-medium">Role</th><th className="font-medium">Location</th>
                <th className="font-medium">Found</th><th className="font-medium">Status</th><th className="font-medium"></th>
              </tr>
            </thead>
            <tbody>
              {data.map((j) => (
                <FragmentRow key={j.id} j={j} open={open === j.id} toggle={() => setOpen(open === j.id ? null : j.id)}
                  onStatus={(s) => change.mutate({ id: j.id, s })} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function FragmentRow({ j, open, toggle, onStatus }) {
  const tone = j.fit_score >= 80 ? "text-go" : j.fit_score >= 65 ? "text-amber" : "text-pencil";
  return (
    <>
      <tr className="border-b border-rule/60 align-top">
        <td className={`py-2.5 font-display text-base font-extrabold ${tone}`}>{j.fit_score ?? "–"}</td>
        <td className="py-2.5 pr-4">
          <a className="font-medium hover:underline" href={j.url} target="_blank" rel="noreferrer">{j.title}</a>
          <div className="text-pencil">{j.company}</div>
        </td>
        <td className="py-2.5 pr-4 text-pencil">{j.location || "—"}</td>
        <td className="py-2.5 pr-4 tabular-nums text-pencil">{fmtDate(j.first_seen)}</td>
        <td className="py-2.5 pr-4">
          {CHANGEABLE.includes(j.status) || j.status === "tailored" ? (
            <select className="field !w-auto !py-1" value={j.status} onChange={(e) => onStatus(e.target.value)} aria-label={`Status for ${j.title}`}>
              {[...new Set([j.status, ...CHANGEABLE])].map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
            </select>
          ) : (
            <span className="text-pencil" title={j.fit_reason || ""}>{STATUS_LABEL[j.status] || j.status}</span>
          )}
        </td>
        <td className="py-2.5 text-right whitespace-nowrap">
          {j.has_resume && (
            <>
              <a className="mr-3 underline" href={`/api/jobs/${encodeURIComponent(j.id)}/resume`}>Resume</a>
              <button className="underline" onClick={toggle} aria-expanded={open}>{open ? "Hide" : "Details"}</button>
            </>
          )}
        </td>
      </tr>
      {open && (
        <tr className="border-b border-rule/60 bg-sheet"><td colSpan={6} className="p-4"><JobFiles id={j.id} /></td></tr>
      )}
    </>
  );
}
