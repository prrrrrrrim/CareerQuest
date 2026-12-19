"""Orchestrates the five stages: parse -> embed/match -> skill tree -> rewrite -> export data."""
import copy
import re
import time

from .embedder import get_embedder
from .impact import score_bullet, score_resume
from .llm import engine_name, rewrite_bullet
from .parser import all_bullets, resume_to_text
from .skills import build_skill_tree, extract_skills
from .timemachine import build_timeline, parse_goal


def _reorder_skills(lines, required):
    out = []
    for line in lines:
        label, sep, body = line.partition(":")
        if not sep:
            label, body = "", line
        toks = [t.strip() for t in re.split(r"[;,|]", body) if t.strip()]
        hit = [t for t in toks if set(extract_skills(t)) & required]
        rest = [t for t in toks if t not in hit]
        joined = ", ".join(hit + rest)
        out.append(f"{label.strip()}: {joined}" if sep else joined)
    return out


def _auto_summary(role_title, have):
    if not have:
        return ""
    skills = ", ".join(have[:5])
    return (f"{role_title} candidate with hands-on experience in {skills}. "
            f"Looking to apply these skills to deliver measurable results.")


def build_optimized(resume: dict, tree: dict, role_title: str, rewrite_all=False):
    """Return (optimized_resume, rewrites). Only bullets scored amber/red are rewritten."""
    opt = copy.deepcopy(resume)
    keywords = tree["have_direct"]
    rewrites = []

    for sec, i, j, text in all_bullets(resume):
        sc = score_bullet(text)
        if sc["label"] == "green" and not rewrite_all:
            continue
        rw = rewrite_bullet(text, keywords)
        rw.update({"section": sec, "entry": i, "index": j})
        rewrites.append(rw)
        if rw["rewrite"] and rw["score"] >= sc["score"]:
            opt[sec][i]["bullets"][j] = rw["rewrite"]
    required = {n["name"] for n in tree["nodes"] if n["required"]}
    opt["skills"] = _reorder_skills(opt.get("skills", []), required)
    if not opt.get("summary"):
        opt["summary"] = _auto_summary(role_title, tree["have_direct"])
    elif tree["have_direct"]:
        # surface (truthfully) the JD-relevant skills already found in this resume
        mentioned = extract_skills(opt["summary"])
        extra = [s for s in tree["have_direct"] if s not in mentioned][:6]
        if extra:
            opt["summary"] = opt["summary"].rstrip(".") + ". Hands-on with " + ", ".join(extra) + "."
    return opt, rewrites


def match_only(resume: dict, jd: str, role: str = ""):
    """Cheap re-match used for live updates while the student edits."""
    emb = get_embedder()
    text = resume_to_text(resume)
    tree = build_skill_tree(text, jd, role)
    return {"similarity": round(emb.doc_similarity(text, jd), 4), "skill_tree": tree,
            "impact": score_resume(resume)}


def analyze(resume: dict, jd: str, goal: str = "", role: str = "", meta=None):
    t0 = time.time()
    emb = get_embedder()
    timings = {}

    t = time.time()
    text = resume_to_text(resume)
    sim_before = emb.doc_similarity(text, jd)
    tree = build_skill_tree(text, jd, role)
    timings["match_ms"] = round((time.time() - t) * 1000, 1)

    t = time.time()
    impact = score_resume(resume)
    timings["impact_ms"] = round((time.time() - t) * 1000, 1)

    g = parse_goal(goal, role)
    role_title = g["family"]
    t = time.time()
    optimized, rewrites = build_optimized(resume, tree, role_title)
    timings["rewrite_ms"] = round((time.time() - t) * 1000, 1)
    sim_after = emb.doc_similarity(resume_to_text(optimized), jd)

    t = time.time()
    timeline = build_timeline(goal, tree["have"], tree["missing"], role)
    timings["timeline_ms"] = round((time.time() - t) * 1000, 1)
    timings["total_ms"] = round((time.time() - t0) * 1000, 1)

    return {
        "resume": resume,
        "optimized": optimized,
        "rewrites": rewrites,
        "impact": impact,
        "impact_after": score_resume(optimized),
        "skill_tree": tree,
        "timeline": timeline,
        "match": {"before": round(sim_before, 4), "after": round(sim_after, 4),
                  "delta": round(sim_after - sim_before, 4)},
        "meta": {**(meta or {}), "embedder": emb.backend, "rewrite_engine": engine_name(),
                 "timings": timings},
    }
