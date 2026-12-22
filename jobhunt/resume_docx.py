"""Write an ATS-friendly .docx resume.

ATS = Applicant Tracking System, the software companies use to read resumes. It reads simple files best:
one column, no tables or text boxes, no header/footer, no images, standard section names, real bullets.
"""
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

from .resume import contact_line, dates

FONT = "Calibri"
BODY = 10  # pt; keep 10-11 so it stays readable


def _rule_below(p):
    """A thin line under a section heading (a paragraph border, which ATS ignores safely)."""
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "808080")):
        bottom.set(qn(k), v)
    bdr.append(bottom)
    pPr.append(bdr)


def _para(doc, text="", bold=False, size=BODY, after=1, align=None, style=None):
    p = doc.add_paragraph(style=style)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    if align:
        p.alignment = align
    if text:
        r = p.add_run(text)
        r.bold = bold
        r.font.size = Pt(size)
        r.font.name = FONT
    return p


def _heading(doc, text):
    p = _para(doc, text.upper(), bold=True, size=11, after=2)
    p.paragraph_format.space_before = Pt(5)
    _rule_below(p)


def _bullet(doc, text):
    p = _para(doc, text, style="List Bullet", after=0)
    p.paragraph_format.left_indent = Inches(0.25)


def _entry_line(doc, left, right):
    p = _para(doc, after=1)
    r = p.add_run(left)
    r.bold = True
    r.font.size = Pt(BODY)
    r.font.name = FONT
    if right:
        r2 = p.add_run(f"  |  {right}")
        r2.font.size = Pt(BODY - 0.5)
        r2.font.name = FONT


def write(r: dict, path):
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = sec.bottom_margin = Inches(0.5)
    sec.left_margin = sec.right_margin = Inches(0.6)
    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(BODY)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)

    b = r["basics"]
    _para(doc, b.get("name", ""), bold=True, size=17, after=0, align=WD_ALIGN_PARAGRAPH.CENTER)
    _para(doc, contact_line(b), size=9.5, after=2, align=WD_ALIGN_PARAGRAPH.CENTER)

    _heading(doc, "Summary")
    _para(doc, r["summary"], after=2)

    _heading(doc, "Skills")
    for cat, items in r["skills"]:
        p = _para(doc, after=1)
        k = p.add_run(f"{cat}: ")
        k.bold = True
        k.font.name = FONT
        v = p.add_run(", ".join(items))
        v.font.name = FONT

    if r["experience"]:
        _heading(doc, "Experience")
        for e in r["experience"]:
            left = f"{e.get('role', '')}, {e.get('company', '')}"
            right = " | ".join(x for x in (e.get("location", ""), dates(e)) if x)
            _entry_line(doc, left, right)
            for x in e["bullets"]:
                _bullet(doc, x)

    if r["projects"]:
        _heading(doc, "Projects")
        for p in r["projects"]:
            right = " | ".join(x for x in (", ".join(p.get("tech") or []), p.get("link", "")) if x)
            _entry_line(doc, p.get("name", ""), right)
            for x in p["bullets"]:
                _bullet(doc, x)

    _heading(doc, "Education")
    for ed in r["education"]:
        _entry_line(doc, f"{ed.get('degree', '')}, {ed.get('institution', '')}",
                    " | ".join(str(x) for x in (dates(ed), ed.get("score")) if x))

    ach, certs = r.get("achievements") or [], r.get("certifications") or []
    if ach or certs:
        _heading(doc, "Achievements & Certifications" if ach and certs else "Achievements" if ach else "Certifications")
        for a in [*ach, *certs]:
            _bullet(doc, str(a))

    doc.core_properties.title = f"{b.get('name', '')} Resume"
    doc.core_properties.author = b.get("name", "")
    doc.save(path)
    return path
