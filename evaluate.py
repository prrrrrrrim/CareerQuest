"""Evaluation for the three proposal metrics (plus rewrite faithfulness).

1. Cosine similarity shift   : resume<->JD similarity before vs after optimization
2. Parsing accuracy (replaces "ATS lexical recovery density"): bullet-level and section-level
   F1 / text recall vs known ground truth, per layout (single / two-column / DOCX)
3. Latency                   : per-stage and per-page processing time
4. Faithfulness              : fraction of rewrites that introduce a number not in the original
                               (must be 0 after the guard)

Usage:  python evaluate.py   (writes eval_report.md)
"""
import difflib
import json
import os
import re
import statistics
import time

os.environ.setdefault("CQ_EMBEDDER", "tfidf")  # deterministic & offline; remove to use SBERT

import make_samples
from app import pipeline
from app.llm import _numbers
from app.parser import extract_text, parse_resume

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, "data", "samples")
JDS = os.path.join(HERE, "data", "jds")


def norm(s):
    return re.sub(r"\W+", " ", s.lower()).strip()


def match(a, b, thr=0.92):
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio() >= thr


def prf(pred, gold):
    gold_left = list(gold)
    tp = 0
    for p in pred:
        hit = next((g for g in gold_left if match(p, g)), None)
        if hit is not None:
            tp += 1
            gold_left.remove(hit)
    prec = tp / len(pred) if pred else 0.0
    rec = tp / len(gold) if gold else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return prec, rec, f1


def text_recall(text, gold_bullets):
    toks = set(norm(text).split())
    gold = norm(" ".join(gold_bullets)).split()
    return sum(1 for t in gold if t in toks) / len(gold) if gold else 1.0


def main():
    make_samples.__dict__["OUT"] = SAMPLES
    os.system(f"cd {HERE} && python3 make_samples.py > /dev/null")
    rows, shifts, lat_stage, lat_page, bad_rewrites, n_rewrites = [], [], [], [], 0, 0
    by_layout = {}
    for fn in sorted(os.listdir(SAMPLES)):
        if fn.endswith(".json"):
            continue
        key = re.sub(r"_(single|twocol|docx)\.(pdf|docx)$", "", fn)
        layout = re.search(r"_(single|twocol|docx)\.", fn).group(1)
        truth = json.load(open(os.path.join(SAMPLES, key + ".json"), encoding="utf-8"))
        jd = open(os.path.join(JDS, key + ".txt"), encoding="utf-8").read()
        data = open(os.path.join(SAMPLES, fn), "rb").read()

        t0 = time.time()
        text, lay, pages = extract_text(fn, data)
        t_parse = (time.time() - t0) * 1000
        resume = parse_resume(text)
        out = pipeline.analyze(resume, jd, "", truth["role"])
        total = t_parse + out["meta"]["timings"]["total_ms"]
        lat_stage.append(total)
        lat_page.append(total / max(pages, 1))

        gold_b = [b for s in ("experience", "projects") for e in truth[s] for b in e["bullets"]]
        pred_b = [b for s in ("experience", "projects") for e in resume[s] for b in e["bullets"]]
        p, r, f1 = prf(pred_b, gold_b)
        sections_expected = ["experience", "projects", "education", "skills"]
        sec_found = sum(1 for s in sections_expected if resume[s])
        rec_txt = text_recall(text, gold_b)
        heading_gold = [e["heading"] for s in ("experience", "projects") for e in truth[s]]
        heading_pred = [e["heading"] for s in ("experience", "projects") for e in resume[s]]
        hp, hr, hf = prf(heading_pred, heading_gold)

        for rw in out["rewrites"]:
            n_rewrites += 1
            if not _numbers(rw["rewrite"]) <= _numbers(rw["original"]):
                bad_rewrites += 1
        shifts.append(out["match"]["delta"])
        by_layout.setdefault(layout, []).append((f1, hf, sec_found / 4, rec_txt))
        rows.append((fn, lay, pages, round(f1, 2), round(hf, 2), f"{sec_found}/4", round(rec_txt, 2),
                     out["match"]["before"], out["match"]["after"], out["impact"]["overall"],
                     out["impact_after"]["overall"], round(total, 1)))

    L = []
    L.append("# CareerQuest evaluation report\n")
    L.append(f"Embedder: `{os.environ.get('CQ_EMBEDDER')}` · samples: {len(rows)} synthetic resumes "
             "(4 roles x single-column / two-column PDF / DOCX)\n")
    L.append("## Per-file results\n")
    L.append("| file | layout detected | pages | bullet F1 | heading F1 | sections | text recall | cos before | cos after | impact before | impact after | ms |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        L.append("| " + " | ".join(str(x) for x in r) + " |")
    L.append("\n## Summary\n")
    L.append("| metric | value |\n|---|---|")
    L.append(f"| Mean cosine shift (after - before) | {statistics.mean(shifts):+.4f} (min {min(shifts):+.4f}, max {max(shifts):+.4f}) |")
    for lay, vals in by_layout.items():
        m = [round(statistics.mean(v[i] for v in vals), 3) for i in range(4)]
        L.append(f"| Parsing [{lay}] bullet F1 / heading F1 / section recall / text recall | {m[0]} / {m[1]} / {m[2]} / {m[3]} |")
    L.append(f"| Mean latency per document (parse+analyze+rewrite) | {statistics.mean(lat_stage):.1f} ms |")
    L.append(f"| Mean latency per page | {statistics.mean(lat_page):.1f} ms |")
    L.append(f"| Rewrites that invented a number | {bad_rewrites} / {n_rewrites} |")
    L.append("\nNotes: the samples are synthetic and the cosine similarity uses TF-IDF vectors unless "
             "sentence-transformers is installed; absolute values are not comparable across embedders.")
    report = "\n".join(L)
    open(os.path.join(HERE, "eval_report.md"), "w", encoding="utf-8").write(report)
    print(report)


if __name__ == "__main__":
    main()
