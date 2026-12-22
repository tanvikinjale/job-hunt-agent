import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { ChipInput, Notice, PageHead } from "../components/bits.jsx";

function Section({ title, hint, children }) {
  return (
    <section className="grid gap-4 border-b border-rule py-6 md:grid-cols-[240px_1fr]">
      <div>
        <h2 className="text-lg font-bold">{title}</h2>
        {hint && <p className="mt-1 text-sm text-pencil">{hint}</p>}
      </div>
      <div className="space-y-4">{children}</div>
    </section>
  );
}

function Field({ label, hint, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-pencil">{hint}</span>}
    </label>
  );
}

const LIMITS = [
  ["max_jobs_to_score", "Openings to score per run"],
  ["min_fit_score", "Lowest fit score to prepare (0-100)"],
  ["max_tailored_per_run", "Applications prepared per run"],
  ["max_revisions", "Extra tailoring rounds"],
  ["max_outreach_per_day", "Emails you can approve per day"],
  ["max_llm_calls_per_run", "AI calls allowed per run"],
];

export default function Settings() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["settings"], queryFn: () => api("/api/settings") });
  const { data: status } = useQuery({ queryKey: ["status"], queryFn: () => api("/api/status") });
  const [c, setC] = useState(null);
  useEffect(() => { if (data) setC(structuredClone(data)); }, [data]);

  const save = useMutation({
    mutationFn: () => api("/api/settings", { method: "PUT", json: c }),
    onSuccess: (d) => { qc.setQueryData(["settings"], d); qc.invalidateQueries({ queryKey: ["status"] }); },
  });

  if (!c) return <p className="text-pencil">Loading…</p>;
  const set = (path, v) => setC((old) => {
    const n = structuredClone(old);
    let o = n;
    path.slice(0, -1).forEach((k) => (o = o[k] ??= {}));
    o[path.at(-1)] = v;
    return n;
  });
  const dirty = JSON.stringify(c) !== JSON.stringify(data);
  const domains = Object.entries(c.company_domains || {});
  const keys = status?.keys || {};

  return (
    <div className="max-w-5xl pb-24">
      <PageHead title="Settings">
        <button className="btn" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>
          {save.isPending ? "Saving…" : dirty ? "Save settings" : "Saved"}
        </button>
      </PageHead>
      {save.error && <Notice kind="error">{save.error.message}</Notice>}

      <Section title="What to look for" hint="A job is kept only if its title matches and its location fits.">
        <Field label="Job titles containing any of" hint="Press Enter after each one.">
          <ChipInput value={c.search.keywords} onChange={(v) => set(["search", "keywords"], v)} placeholder="e.g. ai engineer" />
        </Field>
        <Field label="Skip titles containing" hint="Keeps out senior roles.">
          <ChipInput value={c.search.exclude_keywords} onChange={(v) => set(["search", "exclude_keywords"], v)} placeholder="e.g. senior" />
        </Field>
        <Field label="Locations" hint="Remote jobs are always allowed when “remote” is in this list.">
          <ChipInput value={c.search.locations} onChange={(v) => set(["search", "locations"], v)} placeholder="e.g. mumbai" />
        </Field>
        <Field label="Only openings posted in the last (days)">
          <input type="number" min={1} max={30} className="field max-w-28" value={c.search.max_age_days}
            onChange={(e) => set(["search", "max_age_days"], Number(e.target.value))} />
        </Field>
      </Section>

      <Section title="Companies to watch"
        hint="Open a company's careers page. If the address is boards.greenhouse.io/NAME, jobs.lever.co/NAME or jobs.ashbyhq.com/NAME, add NAME to that list.">
        <Field label="Greenhouse boards"><ChipInput value={c.sources.greenhouse || []} onChange={(v) => set(["sources", "greenhouse"], v)} placeholder="board name" /></Field>
        <Field label="Lever boards"><ChipInput value={c.sources.lever || []} onChange={(v) => set(["sources", "lever"], v)} placeholder="board name" /></Field>
        <Field label="Ashby boards"><ChipInput value={c.sources.ashby || []} onChange={(v) => set(["sources", "ashby"], v)} placeholder="board name" /></Field>
      </Section>

      <Section title="Broad search (Adzuna)" hint="Searches job sites across India. Needs a free key from developer.adzuna.com in your .env file.">
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={!!c.sources.adzuna?.enabled} onChange={(e) => set(["sources", "adzuna", "enabled"], e.target.checked)} />
          Use Adzuna {keys.adzuna ? "" : <span className="text-sm text-stamp">(key not found in .env)</span>}
        </label>
        <Field label="Searches"><ChipInput value={c.sources.adzuna?.queries || []} onChange={(v) => set(["sources", "adzuna", "queries"], v)} placeholder="e.g. python developer" /></Field>
        <Field label="City (leave empty for all of India)">
          <input className="field max-w-64" value={c.sources.adzuna?.where || ""} onChange={(e) => set(["sources", "adzuna", "where"], e.target.value)} />
        </Field>
      </Section>

      <Section title="Recruiter emails" hint="Looked up with Hunter.io (free key in .env) using the company's website.">
        {!keys.hunter && <p className="text-sm text-pencil">No Hunter key yet, so you'll get LinkedIn notes and a search link instead of emails.</p>}
        {domains.map(([k, v], i) => (
          <div key={i} className="flex gap-2">
            <input className="field" value={k} placeholder="board or company name" aria-label="Company"
              onChange={(e) => set(["company_domains"], Object.fromEntries(domains.map(([a, b], j) => (j === i ? [e.target.value, b] : [a, b]))))} />
            <input className="field" value={v} placeholder="company.com" aria-label="Website"
              onChange={(e) => set(["company_domains"], Object.fromEntries(domains.map(([a, b], j) => (j === i ? [a, e.target.value] : [a, b]))))} />
            <button className="btn btn-quiet" aria-label="Remove" onClick={() => set(["company_domains"], Object.fromEntries(domains.filter((_, j) => j !== i)))}>Remove</button>
          </div>
        ))}
        <button className="btn btn-quiet" onClick={() => set(["company_domains"], { ...(c.company_domains || {}), "": "" })}>Add company website</button>
      </Section>

      <Section title="Limits" hint="Small numbers keep quality high and costs low.">
        <div className="grid gap-4 sm:grid-cols-2">
          {LIMITS.map(([k, label]) => (
            <Field key={k} label={label}>
              <input type="number" min={0} className="field max-w-28" value={c.limits[k]}
                onChange={(e) => set(["limits", k], Math.max(0, parseInt(e.target.value || "0", 10)))} />
            </Field>
          ))}
        </div>
      </Section>

      <Section title="Outreach" hint="Approved emails are never sent automatically.">
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={!!c.outreach.use_gmail_drafts} onChange={(e) => set(["outreach", "use_gmail_drafts"], e.target.checked)} />
          Put approved emails in my Gmail Drafts (one-time setup, see the README)
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={!!c.outreach.attach_resume} onChange={(e) => set(["outreach", "attach_resume"], e.target.checked)} />
          Attach the tailored resume to Gmail drafts
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={!!c.sources.demo} onChange={(e) => set(["sources", "demo"], e.target.checked)} />
          Always include the sample jobs (for testing)
        </label>
      </Section>
    </div>
  );
}
