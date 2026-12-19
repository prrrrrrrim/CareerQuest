"""Phase 3 - Dynamic Template Injector: Jinja2 -> HTML -> WeasyPrint -> ATS-safe PDF.

ATS-safe by construction: single column, real text (no images/tables), standard section
headings, standard fonts, bullet lists as <ul>.
"""
import os
import re

from jinja2 import Environment, FileSystemLoader, select_autoescape

_env = Environment(
    loader=FileSystemLoader(os.path.join(os.path.dirname(__file__), "templates")),
    autoescape=select_autoescape(["html"]),
)
ACCENTS = {"classic": "#1F2937", "teal": "#0F766E", "navy": "#1E3A8A"}


def _clean(resume: dict) -> dict:
    r = {k: resume.get(k) for k in
         ("name", "contact", "summary", "skills", "experience", "projects", "education", "other")}
    r["name"] = r["name"] or ""
    for k in ("contact", "skills", "other"):
        r[k] = [x for x in (r[k] or []) if str(x).strip()]
    for k in ("experience", "projects", "education"):
        r[k] = [{"heading": e.get("heading", ""),
                 "bullets": [b for b in e.get("bullets", []) if str(b).strip()]}
                for e in (r[k] or [])]
    return r


def render_html(resume: dict, template: str = "classic") -> str:
    return _env.get_template("resume.html").render(
        r=_clean(resume), accent=ACCENTS.get(template, ACCENTS["classic"]))


def unresolved_placeholders(resume: dict):
    text = " ".join([resume.get("summary", "") or ""] + [
        b for sec in ("experience", "projects", "education") for e in resume.get(sec, [])
        for b in e.get("bullets", [])])
    return re.findall(r"\[[^\]]{1,60}\]", text)


def _render_pdf_reportlab(resume: dict, template: str = "classic") -> bytes:
    """Pure-Python fallback (no system libraries needed, e.g. on Windows).
    Same ATS-safe layout: single column, real text, standard headings, Helvetica."""
    import io
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

    r = _clean(resume)
    acc = colors.HexColor(ACCENTS.get(template, ACCENTS["classic"]))
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=13.5, alignment=TA_LEFT)
    h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24)
    contact = ParagraphStyle("c", parent=base, fontSize=9.5, textColor=colors.HexColor("#333333"))
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14,
                        textColor=acc, spaceBefore=9, spaceAfter=1)
    head = ParagraphStyle("hd", parent=base, fontName="Helvetica-Bold")
    bul = ParagraphStyle("bl", parent=base, leftIndent=14, bulletIndent=3, spaceAfter=1.5)

    def esc(t):
        return escape(str(t))

    story = [Paragraph(esc(r["name"]), h1)]
    if r["contact"]:
        story.append(Paragraph(esc("  |  ".join(r["contact"])), contact))

    def section(title):
        story.extend([Paragraph(title.upper(), h2), HRFlowable(width="100%", thickness=0.7, color=acc,
                                                               spaceBefore=0, spaceAfter=4)])

    if r["summary"]:
        section("Summary")
        story.append(Paragraph(esc(r["summary"]), base))
    if r["skills"]:
        section("Skills")
        story.extend(Paragraph(esc(x), base) for x in r["skills"])
    for key, title in (("experience", "Experience"), ("projects", "Projects"), ("education", "Education")):
        if r[key]:
            section(title)
            for e in r[key]:
                block = []
                if e["heading"]:
                    block.append(Paragraph(esc(e["heading"]), head))
                block.extend(Paragraph(esc(b), bul, bulletText="-") for b in e["bullets"])
                block.append(Spacer(1, 4))
                story.append(KeepTogether(block))
    if r["other"]:
        section("Additional")
        story.extend(Paragraph(esc(x), base) for x in r["other"])

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                      bottomMargin=14 * mm, title=r["name"] or "Resume").build(story)
    return buf.getvalue()


def render_pdf(resume: dict, template: str = "classic") -> bytes:
    """WeasyPrint if its system libraries are installed, otherwise the pure-Python fallback."""
    try:
        from weasyprint import HTML

        return HTML(string=render_html(resume, template)).write_pdf()
    except Exception:  # missing pango/gobject (typical on Windows), or any WeasyPrint failure
        return _render_pdf_reportlab(resume, template)
