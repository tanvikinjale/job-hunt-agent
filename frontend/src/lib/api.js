// Every call to the Python server goes through here.
// The x-jobhunt header proves the request came from this app (the server rejects changes without it).
export async function api(path, { method = "GET", json } = {}) {
  const opts = { method, headers: { "x-jobhunt": "1" } };
  if (json !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(json);
  }
  const r = await fetch(path, opts);
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error((data && data.detail) || r.statusText);
  return data;
}

export const fmtDate = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
};

export const STATUS_LABEL = {
  new: "New", scored: "Scored", skipped: "Not a match", saved: "Saved for next run", shortlisted: "Shortlisted", tailored: "Ready to review",
  approved: "Approved", rejected: "Passed on", applied: "Applied", interviewing: "Interviewing", offer: "Offer", closed: "Closed",
};
