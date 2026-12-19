"""Phase 1 - multi-format ingestion and section segmentation.

PDF  : pdfplumber, with automatic two-column (sidebar) detection
DOCX : python-docx (paragraphs + table cells)
TXT  : decoded as UTF-8

The text is then segmented into a structured resume dict:
  {name, contact, summary, skills[], experience[{heading,bullets[]}],
   projects[...], education[...], other[...]}
"""
import io
import re

BULLET_CHARS = "•·▪●◦‣∙-–—*▪●‣"
DATE_RE = re.compile(
    r"((19|20)\d{2}|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|present|current)", re.I
)
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
HEADING_DATE_RE = re.compile(
    rf"((19|20)\d{{2}}\s*[-–—]+\s*((19|20)\d{{2}}|present|current)|{_MONTH}\s+(19|20)\d{{2}})", re.I
)

HEADINGS = {
    "summary": r"(professional\s+)?(summary|profile|objective|about\s+me)",
    "experience": r"((professional|work|relevant)\s+)?(experience|employment(\s+history)?)|internships?",
    "projects": r"((academic|personal|selected)\s+)?projects?(\s+experience)?",
    "education": r"education(\s+(&|and)\s+training)?|academic\s+background",
    "skills": r"((technical|core)\s+)?skills(\s*(&|and)\s*(tools|technologies))?|technologies|tools",
    "other": r"certifications?|awards?(\s*(&|and)\s*honors)?|honors|activities|leadership|"
             r"publications?|languages|volunteer(ing)?|extracurriculars?",
}
HEADING_RES = {k: re.compile(rf"^\s*({v})\s*:?\s*$", re.I) for k, v in HEADINGS.items()}


# ---------------------------------------------------------------- extraction
def normalize_text(text: str) -> str:
    """Repair glyph artefacts common in real resumes.

    * pdfminer emits "(cid:127)" for bullet glyphs it cannot map -> "•" at line start
    * Symbol/Wingdings private-use bullets (U+F0B7 ...) -> "•"
    * other leftover cid markers and zero-width characters are dropped
    """
    text = re.sub(r"(?m)^[ \t]*\(cid:\d+\)[ \t]*", "• ", text)
    text = re.sub(r"(?m)^[ \t]*[-][ \t]*", "• ", text)
    text = re.sub(r"\(cid:\d+\)", " ", text)
    return re.sub(r"[​‌‍﻿]", "", text)


def _detect_gutter(page):
    """Return an x position separating two text columns, or None."""
    words = page.extract_words()
    if len(words) < 40:
        return None
    w = float(page.width)
    best = None
    x = 0.25 * w
    while x <= 0.75 * w:
        crossing = sum(1 for wd in words if wd["x0"] < x < wd["x1"])
        left = sum(1 for wd in words if wd["x1"] <= x)
        right = sum(1 for wd in words if wd["x0"] >= x)
        n = len(words)
        if crossing <= 1 and left >= 0.15 * n and right >= 0.15 * n:
            if best is None or x - best[-1] > 3:
                best = [x]
            else:
                best.append(x)
        x += 2
    if not best:
        return None
    return best[len(best) // 2]


def extract_pdf(data: bytes):
    import pdfplumber

    pages, layout = [], "single-column"
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            gutter = _detect_gutter(page)
            if gutter:
                layout = "multi-column"
                left = page.crop((0, 0, gutter, page.height)).extract_text() or ""
                right = page.crop((gutter, 0, page.width, page.height)).extract_text() or ""
                pages.append(left + "\n" + right)
            else:
                pages.append(page.extract_text() or "")
    return "\n".join(pages), layout, len(pages)


def extract_docx(data: bytes):
    import docx

    d = docx.Document(io.BytesIO(data))
    lines = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                lines.extend(p.text for p in cell.paragraphs)
    return "\n".join(lines), "docx", 1


def extract_text(filename: str, data: bytes):
    """Returns (text, layout, pages)."""
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        text, layout, pages = extract_pdf(data)
    elif name.endswith(".docx"):
        text, layout, pages = extract_docx(data)
    else:
        text, layout, pages = data.decode("utf-8", errors="ignore"), "text", 1
    return normalize_text(text), layout, pages


# -------------------------------------------------------------- segmentation
def _heading_of(line: str):
    s = line.strip()
    if not s or len(s) > 45:
        return None
    for key, rx in HEADING_RES.items():
        if rx.match(s):
            return key
    return None


def _is_bullet_line(line: str):
    return bool(line) and line[0] in BULLET_CHARS and (len(line) == 1 or line[1] in " \t")


def _clean_bullet(line: str):
    return re.sub(r"^[\s" + re.escape(BULLET_CHARS) + r"]+", "", line).strip()


def parse_resume(text: str) -> dict:
    lines = [re.sub(r"\s+", " ", l).strip() for l in text.replace("\r", "").split("\n")]
    lines = [l for l in lines if l]

    resume = {
        "name": "", "contact": [], "summary": "", "skills": [],
        "experience": [], "projects": [], "education": [], "other": [],
    }
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    phone = re.search(r"\+?\d[\d\s().-]{8,}\d", text)
    links = re.findall(r"(?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com)/[\w./-]+", text, re.I)
    for v in [email.group(0) if email else None, phone.group(0) if phone else None, *links]:
        if v and v not in resume["contact"]:
            resume["contact"].append(v)

    section, entry, prev_was_bullet = None, None, False
    preamble = []
    for line in lines:
        h = _heading_of(line)
        if h:
            section, entry, prev_was_bullet = h, None, False
            continue
        if section is None:
            preamble.append(line)
            continue

        if section == "summary":
            resume["summary"] = (resume["summary"] + " " + _clean_bullet(line)).strip()
        elif section == "skills":
            cl = _clean_bullet(line)
            if resume["skills"] and ":" not in cl and not _is_bullet_line(line):
                prev = resume["skills"][-1]  # wrapped continuation of the previous skills line
                resume["skills"][-1] = prev + ("" if prev.endswith(",") else ",") + " " + cl
            else:
                resume["skills"].append(cl)
        elif section in ("experience", "projects", "education", "other"):
            store = resume[section]
            if section == "other":
                store.append(_clean_bullet(line))
                continue
            is_b = _is_bullet_line(line)
            words = len(line.split())
            # an un-bulleted line carrying a date range is an entry heading, however long
            if not is_b and HEADING_DATE_RE.search(line) and not line.endswith("."):
                if entry is not None and not entry["bullets"]:
                    entry["heading"] = (entry["heading"] + " | " + line).strip(" |")
                else:
                    entry = {"heading": line, "bullets": []}
                    store.append(entry)
                prev_was_bullet = False
                continue
            continuation = (
                not is_b and prev_was_bullet and entry and entry["bullets"]
                and (line[0].islower() or line[0].isdigit()
                     or (not re.search(r"[.!?;]$", entry["bullets"][-1])
                         and not DATE_RE.search(line) and words >= 6))
            )
            if continuation:
                entry["bullets"][-1] = (entry["bullets"][-1] + " " + line).strip()
                continue
            if is_b or (words >= 9 and entry is not None):
                if entry is None:
                    entry = {"heading": "", "bullets": []}
                    store.append(entry)
                entry["bullets"].append(_clean_bullet(line))
                prev_was_bullet = True
            else:
                if entry is not None and not entry["bullets"]:
                    entry["heading"] = (entry["heading"] + " | " + line).strip(" |")
                else:
                    entry = {"heading": line, "bullets": []}
                    store.append(entry)
                prev_was_bullet = False

    if preamble:
        resume["name"] = preamble[0]
        extra = [l for l in preamble[1:] if l not in resume["contact"]]
        long_lines = [l for l in extra if len(l.split()) >= 10]
        if long_lines and not resume["summary"]:
            resume["summary"] = " ".join(long_lines)
    return resume


def resume_to_text(resume: dict) -> str:
    parts = [resume.get("name", ""), " ".join(resume.get("contact", [])), resume.get("summary", "")]
    parts += resume.get("skills", [])
    for sec in ("experience", "projects", "education"):
        for e in resume.get(sec, []):
            parts.append(e.get("heading", ""))
            parts += e.get("bullets", [])
    parts += resume.get("other", [])
    return "\n".join(p for p in parts if p)


def all_bullets(resume: dict):
    """Yield (section, entry_index, bullet_index, text) for scoreable bullets."""
    for sec in ("experience", "projects"):
        for i, e in enumerate(resume.get(sec, [])):
            for j, b in enumerate(e.get("bullets", [])):
                yield sec, i, j, b
