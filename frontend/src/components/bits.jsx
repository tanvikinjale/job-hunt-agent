import { useState } from "react";

export function Stamp({ score }) {
  const color = score >= 80 ? "text-go" : score >= 65 ? "text-amber" : "text-stamp";
  return (
    <span className={`stamp ${color}`} aria-label={`Fit score ${score} out of 100`}>
      <span className="text-center text-xl">
        {score}
        <small>FIT</small>
      </span>
    </span>
  );
}

export function PageHead({ title, children }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-rule pb-4">
      <h1 className="text-3xl font-extrabold">{title}</h1>
      {children}
    </header>
  );
}

export function Notice({ kind = "info", children }) {
  const tone = kind === "error" ? "border-stamp text-stamp" : kind === "ok" ? "border-go text-go" : "border-rule text-pencil";
  return <div className={`rounded border-l-4 bg-sheet px-4 py-3 text-sm ${tone}`}>{children}</div>;
}

/** Type a word and press Enter to add it; click × to remove. */
export function ChipInput({ value = [], onChange, placeholder }) {
  const [text, setText] = useState("");
  const add = () => {
    const parts = text.split(",").map((s) => s.trim()).filter(Boolean);
    if (parts.length) onChange([...value, ...parts.filter((p) => !value.includes(p))]);
    setText("");
  };
  return (
    <div className="field flex flex-wrap gap-1.5">
      {value.map((v) => (
        <span key={v} className="inline-flex items-center gap-1 rounded bg-paper px-2 py-0.5 text-sm">
          {v}
          <button type="button" className="text-pencil hover:text-stamp" aria-label={`Remove ${v}`}
            onClick={() => onChange(value.filter((x) => x !== v))}>×</button>
        </span>
      ))}
      <input
        className="min-w-[8rem] flex-1 bg-transparent px-1 text-sm outline-none"
        value={text}
        placeholder={placeholder}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); }
          if (e.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
        }}
        onBlur={add}
      />
    </div>
  );
}

export function Pills({ items, tone = "plain" }) {
  if (!items?.length) return <span className="text-sm text-pencil">none</span>;
  const cls = tone === "gap" ? "border-stamp/40 text-stamp" : tone === "have" ? "border-go/40 text-go" : "border-rule text-ink";
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map((s) => (
        <span key={s} className={`rounded border px-2 py-0.5 text-sm ${cls}`}>{s}</span>
      ))}
    </div>
  );
}
