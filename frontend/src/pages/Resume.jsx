import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Notice, PageHead } from "../components/bits.jsx";

export default function Resume() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["resume"], queryFn: () => api("/api/resume") });
  const [text, setText] = useState("");
  useEffect(() => { if (data) setText(data.yaml); }, [data]);
  const save = useMutation({
    mutationFn: () => api("/api/resume", { method: "PUT", json: { yaml: text } }),
    onSuccess: (d) => { qc.setQueryData(["resume"], d); qc.invalidateQueries({ queryKey: ["status"] }); },
  });
  const dirty = data && text !== data.yaml;
  const info = data?.info;

  return (
    <div className="max-w-5xl">
      <PageHead title="Master resume">
        <button className="btn" disabled={(!dirty && data?.exists) || save.isPending} onClick={() => save.mutate()}>
          {save.isPending ? "Saving…" : data?.exists ? (dirty ? "Save resume" : "Saved") : "Create my master resume"}
        </button>
      </PageHead>
      <div className="mb-5 grid gap-6 md:grid-cols-[1fr_260px]">
        <div className="space-y-2 text-[15px]">
          <p className="max-w-prose">
            Everything the agent may use, in one place. Each tailored resume only picks, reorders and rephrases what's written
            here. It can't add a skill, number or result you haven't listed, so include every real detail, especially numbers.
          </p>
          {!data?.exists && <Notice>This is the example. Replace it with your details and press “Create my master resume”.</Notice>}
          {save.error && <Notice kind="error">{save.error.message}</Notice>}
          {save.isSuccess && !dirty && <Notice kind="ok">Saved. The previous version is kept as master_resume.yaml.bak.</Notice>}
        </div>
        {info && !info.error && (
          <dl className="grid grid-cols-2 gap-y-1 self-start border-l border-rule pl-5 text-sm">
            <dt className="text-pencil">Name</dt><dd>{info.name}</dd>
            <dt className="text-pencil">Skills</dt><dd>{info.skills}</dd>
            <dt className="text-pencil">Jobs</dt><dd>{info.experience}</dd>
            <dt className="text-pencil">Projects</dt><dd>{info.projects}</dd>
          </dl>
        )}
        {info?.error && <Notice kind="error">{info.error}</Notice>}
      </div>
      <textarea
        className="field min-h-[70vh] font-[ui-monospace,Consolas,monospace] text-[13px] leading-relaxed"
        spellCheck={false}
        value={text}
        onChange={(e) => setText(e.target.value)}
        aria-label="Master resume (YAML)"
      />
      <p className="mt-2 text-sm text-pencil">
        Format: YAML. Keep the indentation (two spaces) and the dash before each bullet. Lines starting with # are notes.
      </p>
    </div>
  );
}
