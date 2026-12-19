"""Phase 2 - bullet rewriting.

Primary  : local Llama 3 / Mistral through Ollama (http://localhost:11434, override with
           CQ_OLLAMA_URL / CQ_OLLAMA_MODEL). Used automatically when reachable.
Fallback : deterministic rule-based rewriter (always available, offline).

Hallucination guard (applies to BOTH): the rewrite may not contain a number that is not
already in the original bullet. Any invented number is replaced by a [placeholder]
the student must fill in with their real figure.
"""
import json
import os
import re
import time
import urllib.request

from .impact import PLACEHOLDER_RX, WEAK_RX, first_word, is_action_verb, score_bullet

OLLAMA_URL = os.environ.get("CQ_OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("CQ_OLLAMA_MODEL", "llama3")
_ollama_ok = {"checked": 0.0, "ok": False}

GERUND = {
    "managing": "Managed", "building": "Built", "developing": "Developed", "writing": "Wrote",
    "testing": "Tested", "creating": "Created", "maintaining": "Maintained",
    "analyzing": "Analyzed", "analysing": "Analyzed", "leading": "Led", "designing": "Designed",
    "implementing": "Implemented", "running": "Ran", "coordinating": "Coordinated",
    "organizing": "Organized", "organising": "Organized", "preparing": "Prepared",
    "handling": "Handled", "supporting": "Supported", "monitoring": "Monitored",
    "cleaning": "Cleaned", "collecting": "Collected", "presenting": "Presented",
    "reviewing": "Reviewed", "training": "Trained", "updating": "Updated", "tracking": "Tracked",
    "researching": "Researched", "scheduling": "Scheduled", "documenting": "Documented",
    "grading": "Graded", "answering": "Answered", "tutoring": "Tutored", "teaching": "Taught",
    "assisting": "Assisted", "processing": "Processed", "reporting": "Reported",
    "automating": "Automated", "debugging": "Debugged", "deploying": "Deployed",
}
# Neutral verbs only: the rewriter must not claim more ownership than the original bullet did.
NOUN_VERB = [
    (r"meeting|event", "Organized"), (r"report", "Prepared"), (r"dashboard", "Built"),
    (r"\btests?\b|testing", "Executed"), (r"database", "Maintained"),
    (r"present", "Presented"), (r"research", "Researched"), (r"document", "Documented"),
]
METRIC_HINT = [
    (r"meeting|schedul|event", "team efficiency"),
    (r"report|dashboard", "report turnaround time"),
    (r"test|bug|code|feature|app|deploy", "release quality"),
    (r"customer|client|support|student", "response time"),
    (r"model|predict|classif|recommend", "model accuracy"),
    (r"sales|revenue", "revenue"),
]
FILLER_RX = re.compile(r"\b(various|several|some|many|etc\.?)\b\s*", re.I)


def _ollama_available() -> bool:
    now = time.time()
    if now - _ollama_ok["checked"] < 30:
        return _ollama_ok["ok"]
    _ollama_ok["checked"] = now
    try:
        urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=1).read()
        _ollama_ok["ok"] = True
    except Exception:
        _ollama_ok["ok"] = False
    return _ollama_ok["ok"]


def engine_name() -> str:
    return f"ollama:{OLLAMA_MODEL}" if _ollama_available() else "rule-based (offline fallback)"


def _numbers(text: str):
    return set(re.findall(r"\d+(?:\.\d+)?", PLACEHOLDER_RX.sub(" ", text)))


def guard_numbers(original: str, rewrite: str):
    """Replace any number in `rewrite` that is not present in `original`."""
    allowed = _numbers(original)
    replaced = []

    def sub(m):
        if m.group(0) in allowed:
            return m.group(0)
        replaced.append(m.group(0))
        return "[X]"

    parts = re.split(r"(\[[^\]]{1,60}\])", rewrite)
    out = []
    for p in parts:
        out.append(p if p.startswith("[") and p.endswith("]") else re.sub(r"\d+(?:\.\d+)?", sub, p))
    return "".join(out), replaced


def _llm_rewrite(bullet: str, keywords):
    prompt = (
        "Rewrite this resume bullet to be a single, concise, high-impact line.\n"
        "Rules: start with a strong past-tense action verb; keep it truthful; do NOT invent any "
        "number, tool or result - where a metric belongs write a placeholder like [X]% or [N]; "
        "only mention these keywords if they already fit the bullet: "
        f"{', '.join(keywords[:8]) or 'none'}.\n"
        f"Bullet: {bullet}\nRewritten bullet (output only the bullet):"
    )
    body = json.dumps({"model": OLLAMA_MODEL, "prompt": prompt, "stream": False,
                       "options": {"temperature": 0.3}}).encode()
    req = urllib.request.Request(OLLAMA_URL + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        txt = json.loads(r.read())["response"].strip()
    return txt.splitlines()[0].strip().strip('"').lstrip("-•* ").strip()


def _rule_rewrite(bullet: str, keywords):
    t = bullet.strip().rstrip(".")
    low = t.lower()

    rest, stripped = t, False
    for rx in WEAK_RX:
        m = re.match(rf"\s*(?:was\s+)?{rx.pattern}\s*", t, re.I)
        if m:
            rest, stripped = t[m.end():].strip(), True
            break
    rest = FILLER_RX.sub("", rest).strip()

    if stripped:
        fw = first_word(rest)
        if fw in GERUND:
            result = f"{GERUND[fw]} {rest[len(fw):].strip()}"
        else:
            verb = next((v for pat, v in NOUN_VERB if re.search(pat, rest, re.I)), "Supported")
            result = f"{verb} {rest}"
    else:
        fw = first_word(t)
        if is_action_verb(fw) or (fw.endswith("ed") and len(fw) > 4):
            result = t
        elif fw in GERUND:
            result = f"{GERUND[fw]} {t[len(fw):].strip()}"
        else:
            result = f"Supported {t[0].lower() + t[1:]}" if t else t

    # keep tense parallel: "... and answering ..." -> "... and answered ..."
    result = re.sub(r"\b(and|,)\s+([a-z]+ing)\b",
                    lambda m: f"{m.group(1)} {GERUND[m.group(2)].lower()}"
                    if m.group(2) in GERUND else m.group(0), result)

    # add a metric placeholder if the bullet shows no result
    types = {s["type"] for s in score_bullet(result)["spans"]}
    if not (types & {"metric", "placeholder"}):
        hint = next((h for pat, h in METRIC_HINT if re.search(pat, low)), "metric")
        result += f", improving [{hint}] by [X]%"
    return result[0].upper() + result[1:]


def rewrite_bullet(bullet: str, keywords=None) -> dict:
    keywords = keywords or []
    t0 = time.time()
    engine = "rule-based"
    text = None
    if _ollama_available():
        try:
            text = _llm_rewrite(bullet, keywords)
            engine = f"ollama:{OLLAMA_MODEL}"
        except Exception:
            text = None
    if not text:
        text = _rule_rewrite(bullet, keywords)
        engine = "rule-based"
    text, replaced = guard_numbers(bullet, text)
    sc = score_bullet(text)
    return {
        "original": bullet, "rewrite": text, "engine": engine,
        "needs_input": PLACEHOLDER_RX.findall(text),
        "guard_replaced": replaced,
        "score": sc["score"], "label": sc["label"],
        "latency_ms": round((time.time() - t0) * 1000, 1),
    }
