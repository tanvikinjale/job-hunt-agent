"""Master resume loading, tailoring guards and plain-text rendering.

The golden rule: a tailored resume may only REORDER, SELECT and REPHRASE what is already in your
master resume. `apply_tailoring` enforces that in code, so a bad AI answer can't add fake skills or numbers.
"""
import re

import yaml

from .utils import EVERYDAY_WORDS, TECH_TERMS, contains_term, norm, supported_by

NUM_RE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:%|\+|x|k|lakh|cr)?", re.I)
BULLETS_LATEST, BULLETS_OLDER, BULLETS_OLDEST, BULLETS_PROJECT = 4, 2, 1, 2
YEARS_RE = re.compile(r"\b\d+\+?\s*(?:years?|yrs?)\b", re.I)


# ---------- loading ----------
def load_master(path) -> dict:
    m = yaml.safe_load(open(path, encoding="utf-8").read())
    for key, prefix in (("experience", "e"), ("projects", "p")):
        for i, entry in enumerate(m.get(key) or [], 1):
            entry["id"] = f"{prefix}{i}"
            entry["bullets"] = [{"id": f"{prefix}{i}.b{j}", "text": (b["text"] if isinstance(b, dict) else str(b)).strip()}
                                for j, b in enumerate(entry.get("bullets") or [], 1)]
    m.setdefault("skills", {})
    m.setdefault("education", [])
    m.setdefault("certifications", [])
    m.setdefault("achievements", [])
    return m


def all_skills(m) -> list:
    out = []
    for items in (m.get("skills") or {}).values():
        out += [s for s in items if s not in out]
    for p in m.get("projects") or []:
        out += [t for t in p.get("tech") or [] if t not in out]
    return out


def full_text(m) -> str:
    """Everything in the master resume as one string (used to check what is truthfully supported)."""
    parts = [m.get("summary", ""), " ".join(all_skills(m))]
    for key in ("experience", "projects"):
        for e in m.get(key) or []:
            parts += [e.get("role", ""), e.get("name", ""), e.get("company", ""), " ".join(e.get("tech") or [])]
            parts += [b["text"] for b in e["bullets"]]
    for ed in m.get("education") or []:
        parts += [str(v) for v in ed.values()]
    parts += [str(c) for c in (m.get("certifications") or []) + (m.get("achievements") or [])]
    return "\n".join(p for p in parts if p)


def for_prompt(m) -> str:
    """Master resume with ids, for the AI."""
    lines = [f"SUMMARY: {m.get('summary', '')}", "SKILLS: " + ", ".join(all_skills(m)), "", "EXPERIENCE:"]
    for e in m.get("experience") or []:
        lines.append(f"[{e['id']}] {e.get('role')} at {e.get('company')} ({e.get('start')} - {e.get('end')})")
        lines += [f"   ({b['id']}) {b['text']}" for b in e["bullets"]]
    lines.append("\nPROJECTS:")
    for p in m.get("projects") or []:
        lines.append(f"[{p['id']}] {p.get('name')} | tech: {', '.join(p.get('tech') or [])}")
        lines += [f"   ({b['id']}) {b['text']}" for b in p["bullets"]]
    lines.append("\nEDUCATION: " + "; ".join(f"{e.get('degree')}, {e.get('institution')} ({e.get('end')})" for e in m["education"]))
    return "\n".join(lines)


# ---------- guards ----------
NAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#]*(?:[./][A-Za-z0-9+#]+)*")


def _unknown_names(new: str, known: str) -> list:
    """Words written like a product or company name ('Snowflake', 'DynamoDB') that `known` never mentions.
    This catches tools that are in no skill list. The first word of a sentence is always capitalised, so it only
    counts if it also has a capital later on."""
    out = []
    for hit in NAME_RE.finditer(new):
        word, before = hit.group(), new[:hit.start()].rstrip()
        starts_sentence = not before or before[-1] in ".!?:;"
        looks_like_name = any(c.isupper() for c in word[1:]) or (word[0].isupper() and not starts_sentence)
        if len(word) > 1 and looks_like_name:
            forms = {word, word + "s", word[:-1] if word.endswith("s") else word}     # LLM / LLMs
            if not any(supported_by(known, f) for f in forms):
                out.append(word)
    return out


def _invented_terms(new: str, original: str, master_txt: str, vocab) -> list:
    """Skills/tools named in `new` that the master resume never mentions. Checks the job's keywords, the well-known
    skills in TECH_TERMS, and anything else that looks like a name."""
    known = f"{original}\n{master_txt}"
    bad, rest = [], new
    for k in dict.fromkeys([*vocab, *TECH_TERMS]):
        if not contains_term(new, k):
            continue
        if supported_by(known, k):
            rest = re.sub(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", " ", rest, flags=re.I)
        elif k in vocab or k not in EVERYDAY_WORDS or re.search(rf"\b{re.escape(k)}\b", new):
            bad.append(k)
    return bad + [n for n in _unknown_names(rest, known) if not any(contains_term(b, n) for b in bad)]


def _new_numbers(new: str, original: str) -> list:
    have = {norm(n) for n in NUM_RE.findall(original)}
    return [n for n in NUM_RE.findall(new) if norm(n) not in have and norm(n).rstrip("%+xk") not in {h.rstrip("%+xk") for h in have}]


def safe_rewrite(new: str, original: str, master_txt: str, vocab, notes: list, label: str) -> str:
    new = (new or "").strip()
    if not new or new == original:
        return original
    bad = _invented_terms(new, original, master_txt, vocab)
    nums = _new_numbers(new, original)
    if bad or nums:
        notes.append(f"{label}: kept original wording (AI added {', '.join(bad + nums)} which isn't in your master resume)")
        return original
    return new


def apply_tailoring(m: dict, t: dict, jd_vocab: list, max_projects: int = 3):
    """Build the tailored resume from the AI's choices, rejecting anything not backed by the master."""
    notes = []
    master_txt = full_text(m)
    vocab = sorted({*jd_vocab, *all_skills(m)}, key=len, reverse=True)

    # skills: only ones in the master, in the AI's order, grouped by your categories
    master_sk = {norm(s): s for s in all_skills(m)}
    jd_sk = {norm(k): k for k in jd_vocab}
    chosen, extra = [], []
    for s in t.get("skills") or []:
        real = master_sk.get(norm(s))
        if real:
            if real not in chosen:
                chosen.append(real)
        elif norm(s) in jd_sk and supported_by(master_txt, jd_sk[norm(s)]):
            # e.g. 'Pytest' appears in a bullet but not in your skills list: truthful, so allow it
            if jd_sk[norm(s)] not in chosen:
                chosen.append(jd_sk[norm(s)])
                extra.append(jd_sk[norm(s)])
        else:
            notes.append(f"skills: dropped '{s}' (not in your master resume)")
    rank = {s: i for i, s in enumerate(chosen)}
    groups = []
    for cat, items in (m.get("skills") or {}).items():
        keep = sorted([s for s in items if s in rank], key=lambda s: rank[s])
        if keep:
            groups.append((cat, keep, min(rank[s] for s in keep)))
    if extra:
        groups.append(("Other", extra, min(rank[s] for s in extra)))
    groups.sort(key=lambda g: g[2])

    summary = t.get("summary") or m.get("summary", "")
    if YEARS_RE.search(summary) and not YEARS_RE.search(master_txt):
        notes.append("summary: removed a 'years of experience' claim")
        summary = m.get("summary", "")
    summary = safe_rewrite(summary, m.get("summary", ""), master_txt, vocab, notes, "summary")

    def build(key, picks, keep_all):
        entries = {e["id"]: e for e in m.get(key) or []}
        by_id = {pk["entry_id"]: pk for pk in picks or [] if pk.get("entry_id") in entries}
        order = list(entries) if keep_all else [eid for eid in (pk["entry_id"] for pk in picks or []) if eid in entries]
        out = []
        for eid in dict.fromkeys(order):
            e = entries[eid]
            originals = {b["id"]: b["text"] for b in e["bullets"]}
            bullets, used = [], set()
            for b in (by_id.get(eid) or {}).get("bullets") or []:
                sid = b.get("source_id")
                if sid not in originals or sid in used:
                    continue
                used.add(sid)
                bullets.append(safe_rewrite(b.get("text"), originals[sid], master_txt, vocab, notes, sid))
            if not bullets:
                bullets = [b["text"] for b in e["bullets"][:3]]
            item = {k: v for k, v in e.items() if k not in ("bullets", "id")}
            item["bullets"] = bullets
            out.append(item)
        return out

    experience = build("experience", t.get("experience"), keep_all=True)
    projects = build("projects", t.get("projects"), keep_all=False)[:max_projects]
    if not projects:
        projects = build("projects", [{"entry_id": p["id"], "bullets": []} for p in m.get("projects") or []], False)[:max_projects]
    # One-page budget: latest job 4 bullets, next job 2, older jobs 1, projects 2 (the most relevant come first)
    for i, e in enumerate(experience):
        cap = BULLETS_LATEST if i == 0 else BULLETS_OLDER if i == 1 else BULLETS_OLDEST
        e["bullets"] = e["bullets"][:cap]
    for p in projects:
        p["bullets"] = p["bullets"][:BULLETS_PROJECT]

    return {
        "basics": m.get("basics", {}),
        "summary": summary,
        "skills": [(cat, items) for cat, items, _ in groups],
        "experience": experience,
        "projects": projects,
        "education": m.get("education", []),
        "achievements": m.get("achievements", []),
        "certifications": m.get("certifications", []),
    }, notes


def local_tailor(m: dict, keywords: list) -> dict:
    """No-AI tailoring: put the bullets, projects and skills that mention the job's keywords first."""
    def hits(text):
        return sum(contains_term(text, k) for k in keywords)

    skills = sorted(all_skills(m), key=lambda s: -int(any(norm(s) == norm(k) for k in keywords)))
    exp = [{"entry_id": e["id"], "bullets": [{"source_id": b["id"], "text": b["text"]}
                                             for b in sorted(e["bullets"], key=lambda b: -hits(b["text"]))[:4]]}
           for e in m.get("experience") or []]
    projs = sorted(m.get("projects") or [], key=lambda p: -hits(" ".join([*(p.get("tech") or []), *[b["text"] for b in p["bullets"]]])))
    proj = [{"entry_id": p["id"], "bullets": [{"source_id": b["id"], "text": b["text"]}
                                              for b in sorted(p["bullets"], key=lambda b: -hits(b["text"]))[:3]]}
            for p in projs[:3]]
    return {"summary": m.get("summary", ""), "skills": skills, "experience": exp, "projects": proj}


# ---------- rendering ----------
def contact_line(b: dict) -> str:
    return " | ".join(str(b[k]) for k in ("email", "phone", "location", "linkedin", "github", "portfolio") if b.get(k))


def dates(e) -> str:
    return " - ".join(str(x) for x in (e.get("start"), e.get("end")) if x)


def to_text(r: dict, contact: bool = True) -> str:
    """The resume as plain text. Use contact=False for AI prompts: the AI never needs your phone or email."""
    b = r["basics"]
    out = [b.get("name", ""), *([contact_line(b)] if contact else []), "", "SUMMARY", r["summary"], "", "SKILLS"]
    out += [f"{cat}: {', '.join(items)}" for cat, items in r["skills"]]
    if r["experience"]:
        out += ["", "EXPERIENCE"]
        for e in r["experience"]:
            out.append(f"{e.get('role', '')} | {e.get('company', '')} | {e.get('location', '')} | {dates(e)}")
            out += [f"- {x}" for x in e["bullets"]]
    if r["projects"]:
        out += ["", "PROJECTS"]
        for p in r["projects"]:
            out.append(f"{p.get('name', '')} | {', '.join(p.get('tech') or [])}" + (f" | {p['link']}" if p.get("link") else ""))
            out += [f"- {x}" for x in p["bullets"]]
    out += ["", "EDUCATION"]
    for ed in r["education"]:
        out.append(" | ".join(str(x) for x in (ed.get("degree"), ed.get("institution"), dates(ed), ed.get("score")) if x))
    if r.get("achievements"):
        out += ["", "ACHIEVEMENTS"] + [f"- {a}" for a in r["achievements"]]
    if r.get("certifications"):
        out += ["", "CERTIFICATIONS"] + [f"- {c}" for c in r["certifications"]]
    return "\n".join(out).strip() + "\n"
