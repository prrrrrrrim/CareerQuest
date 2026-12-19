"""The 'Resume Time Machine' - backward-chain a long-term goal into yearly milestones.

Algorithm:
  1. Parse the goal ("Senior AI Engineer in 5 years") -> role family, level, horizon N.
  2. Target skill set T = role preset skills  U  the student's missing JD skills,
     expanded with all prerequisites.
  3. Walk back from the goal: peel off the top layer (skills nothing else depends on), then
     their prerequisites, ... to rank how close each skill is to the goal.
  4. Order the skills foundation-first by prerequisite depth and spread them over the N years.
  5. Skills the student already has are shown as 'have', not scheduled.
"""
import math
import re

from .skills import ROLE_PRESETS, TAXONOMY, _closure, learning_path

FAMILY_KEYWORDS = [
    (r"\bai\b|machine learning|\bml\b|deep learning|llm", "AI Engineer"),
    (r"data (analyst|analytics)|analyst|business intelligence|\bbi\b", "Data Analyst"),
    (r"data scientist", "AI Engineer"),
    (r"product", "Product Manager"),
    (r"software|backend|back-end|frontend|front-end|full.?stack|developer|\bswe\b|engineer", "Software Engineer"),
]
EXPERIENCE = [
    "Publish one portfolio project with a measurable result",
    "Complete an internship, research project or open-source contribution",
    "Hold your first full-time or equivalent role at junior level",
    "Own a feature or project end to end and report its impact",
    "Mentor others and own outcomes at senior scope",
]


def parse_goal(goal: str, fallback_role: str = ""):
    goal = (goal or "").strip()
    if not goal:  # no goal typed: fall back to the selected role, not a hard-coded one
        goal = f"{fallback_role} in 5 years" if fallback_role in ROLE_PRESETS else "Senior AI Engineer in 5 years"
    m = re.search(r"in\s+(\d+)\s*(?:years?|yrs?)", goal, re.I)
    years = int(m.group(1)) if m else 5
    years = max(1, min(years, 10))
    title = re.sub(r"\s*in\s+\d+\s*(?:years?|yrs?).*$", "", goal, flags=re.I).strip() or goal
    family = None
    for pat, fam in FAMILY_KEYWORDS:
        if re.search(pat, goal, re.I):
            family = fam
            break
    if family is None:
        family = fallback_role if fallback_role in ROLE_PRESETS else "AI Engineer"
    level = "Senior" if re.search(r"senior|lead|staff|principal", goal, re.I) else ""
    return {"title": title, "years": years, "family": family, "level": level}


def _layers_top_down(skills):
    remaining = set(skills)
    layers = []
    while remaining:
        needed_by_others = set()
        for s in remaining:
            needed_by_others.update(p for p in TAXONOMY[s][2] if p in remaining)
        top = sorted(s for s in remaining if s not in needed_by_others)
        if not top:  # defensive: cycle
            top = sorted(remaining)
        layers.append(top)
        remaining -= set(top)
    return layers


def _depth(skill, universe, memo=None):
    memo = {} if memo is None else memo
    if skill in memo:
        return memo[skill]
    pre = [p for p in TAXONOMY[skill][2] if p in universe]
    memo[skill] = 0 if not pre else 1 + max(_depth(p, universe, memo) for p in pre)
    return memo[skill]


def _chunk(seq, n):
    """Split seq into n contiguous chunks, as even as possible."""
    size, extra = divmod(len(seq), n)
    out, i = [], 0
    for k in range(n):
        step = size + (1 if k < extra else 0)
        out.append(seq[i:i + step])
        i += step
    return out


def build_timeline(goal: str, have, missing, role: str = ""):
    g = parse_goal(goal, role)
    n, fam = g["years"], g["family"]
    have = set(have)
    target = _closure(set(ROLE_PRESETS[fam]) | set(missing))
    layers = _layers_top_down(target)
    top_rank = {s: i for i, layer in enumerate(layers) for s in layer}
    depth = {s: _depth(s, target) for s in target}
    ordered = sorted((s for s in target if s not in have),
                     key=lambda s: (depth[s], -top_rank[s], s))
    chunks = _chunk(ordered, n)

    years = []
    for y in range(1, n + 1):
        r = y / n
        base = fam
        if r < 1 and r <= 0.25:
            stage, title = "Foundations", "Student / intern"
        elif r <= 0.5 and r < 1:
            stage, title = "Applied practice", f"Junior {base}"
        elif r <= 0.75 and r < 1:
            stage, title = "Professional experience", base
        elif r < 1:
            stage, title = "Ownership", f"{base} (mid-level)"
        else:
            stage, title = "Goal reached", g["title"]
        exp = EXPERIENCE[min(len(EXPERIENCE) - 1, int(math.floor((y - 1) / n * len(EXPERIENCE))))]
        if y == n:
            exp = EXPERIENCE[-1] if g["level"] == "Senior" else EXPERIENCE[-2]
        skills = chunks[y - 1]
        years.append({
            "year": y, "stage": stage, "title": title,
            "skills": [{"name": s, "first_step": learning_path(s)[0]} for s in skills],
            "experience": exp,
            "project": (f"Build and publish a project that applies {', '.join(skills[:2])}"
                        if skills else "Deepen a portfolio project and measure its impact"),
            "resume_target": "Add 2 bullets with real, verifiable metrics from this year's work: [X]% / [N] users / [T] time saved",
        })
    return {"goal": g, "years": years, "already_have": sorted(have & target)}
