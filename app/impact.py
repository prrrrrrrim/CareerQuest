"""Linter-style Impact Score for resume bullets.

Green  (>= 70): strong action verb + quantified result
Amber  (45-69): partially there
Red    (< 45) : passive / vague / no result
"""
import re

STRONG_VERBS = set("""
achieved accelerated analyzed architected automated boosted built championed cut created
delivered deployed designed developed directed drove eliminated engineered established
executed expanded generated grew implemented improved increased initiated integrated introduced
launched led managed mentored migrated modeled negotiated optimized orchestrated organized
owned partnered pioneered planned produced programmed raised rebuilt redesigned reduced refactored
resolved saved scaled shipped simplified solved spearheaded streamlined strengthened trained
transformed trimmed unified won wrote coordinated collaborated conducted evaluated forecasted
presented prototyped researched tested validated visualized extracted cleaned classified
""".split())

WEAK_PATTERNS = [
    r"\bresponsible for\b", r"\bduties (?:included|include)\b", r"\bworked (?:on|with)\b",
    r"\bhelped(?: with| to)?\b", r"\bassisted(?: with| in)?\b", r"\binvolved in\b",
    r"\btasked with\b", r"\bparticipated in\b", r"\bin charge of\b", r"\bwas part of\b",
    r"\bvarious\b", r"\betc\.?\b", r"\bseveral\b", r"\bsome\b", r"\bgot\b",
]
WEAK_RX = [re.compile(p, re.I) for p in WEAK_PATTERNS]
PASSIVE_RX = re.compile(r"\b(?:was|were|been|being)\s+\w+(?:ed|en)\b(?:\s+by\b)?", re.I)
METRIC_RX = re.compile(
    r"(\$\s?\d[\d,.]*\s?[kmb]?|\b\d+(?:\.\d+)?\s?(?:%|x\b|k\b|m\b|\+)|\b\d{2,}(?:,\d{3})*\b)",
    re.I,
)
PLACEHOLDER_RX = re.compile(r"\[[^\]]{1,60}\]")
OUTCOME_RX = re.compile(
    r"\b(reduc|increas|improv|sav|grew|grow|boost|cut|accelerat|decreas|eliminat|generat|"
    r"rais|doubl|tripl|achiev|won|top|rank|faster|lower|higher|growth)\w*", re.I)


def first_word(text: str) -> str:
    m = re.match(r"\s*([A-Za-z][A-Za-z-]*)", text)
    return m.group(1).lower() if m else ""


def is_action_verb(word: str) -> bool:
    """Known strong verb, or a past-tense / hyphenated one (fine-tuned, co-led, re-engineered)."""
    return word in STRONG_VERBS or ("-" in word and word.endswith("ed"))


def score_bullet(text: str) -> dict:
    t = (text or "").strip()
    reasons, spans = [], []
    if not t:
        return {"score": 0, "label": "red", "verdict": "empty", "reasons": ["Empty bullet"],
                "spans": [], "has_placeholder": False}

    score = 30
    fw = first_word(t)
    if is_action_verb(fw):
        score += 25
        reasons.append(f"Starts with a strong action verb ({fw})")
    else:
        reasons.append("Does not start with a strong action verb")

    weak_hit = False
    for rx in WEAK_RX:
        for m in rx.finditer(t):
            weak_hit = True
            spans.append({"start": m.start(), "end": m.end(), "type": "weak"})
    if weak_hit:
        score -= 25
        reasons.append("Contains passive / vague phrasing")
    if PASSIVE_RX.search(t):
        score -= 10
        reasons.append("Passive voice")
        for m in PASSIVE_RX.finditer(t):
            spans.append({"start": m.start(), "end": m.end(), "type": "weak"})

    placeholders = PLACEHOLDER_RX.findall(t)
    clean = PLACEHOLDER_RX.sub(" ", t)
    metrics = list(METRIC_RX.finditer(clean))
    if metrics:
        score += 30
        reasons.append("Contains a quantified result")
        for m in METRIC_RX.finditer(t):
            if not any(p.start() <= m.start() < p.end() for p in PLACEHOLDER_RX.finditer(t)):
                spans.append({"start": m.start(), "end": m.end(), "type": "metric"})
    else:
        reasons.append("No measurable result (add a number, %, time or scale)")
    for m in PLACEHOLDER_RX.finditer(t):
        spans.append({"start": m.start(), "end": m.end(), "type": "placeholder"})
    if placeholders:
        score = min(score, 69)
        reasons.append("Fill in the [placeholder] with your real number")

    if OUTCOME_RX.search(t):
        score += 10
        reasons.append("Shows an outcome")

    n = len(t.split())
    if n < 6:
        score -= 10
        reasons.append("Too short to show scope")
    elif n > 35:
        score -= 8
        reasons.append("Too long - aim for one or two lines")

    score = max(0, min(100, score))
    label = "green" if score >= 70 else "amber" if score >= 45 else "red"
    verdict = {"green": "strong", "amber": "okay", "red": "weak"}[label]
    return {"score": score, "label": label, "verdict": verdict, "reasons": reasons,
            "spans": sorted(spans, key=lambda s: s["start"]), "has_placeholder": bool(placeholders)}


def score_resume(resume: dict) -> dict:
    items = []
    for sec in ("experience", "projects"):
        for i, e in enumerate(resume.get(sec, [])):
            for j, b in enumerate(e.get("bullets", [])):
                r = score_bullet(b)
                r.update({"section": sec, "entry": i, "index": j, "text": b})
                items.append(r)
    overall = round(sum(x["score"] for x in items) / len(items)) if items else 0
    counts = {k: sum(1 for x in items if x["label"] == k) for k in ("green", "amber", "red")}
    return {"overall": overall, "counts": counts, "bullets": items}
