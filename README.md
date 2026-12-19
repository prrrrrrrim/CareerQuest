# CareerQuest - AI-Powered Resume & Career Optimizer

Working implementation of the final-project proposal: resume parsing, per-skill gap detection
rendered as an interactive **Skill Tree**, a linter-style **Impact Score** overlay, the
**Resume Time Machine**, and an **ATS-safe PDF export**.

## Run

Needs Python 3.10+. Run these inside the project folder.

**Windows (PowerShell)**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
```

**Mac / Linux**
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./run.sh        # or: python3 -m uvicorn app.main:app --port 8000
```

Then open http://localhost:8000, click **Load sample**, then **Analyze**.

```bash
python make_samples.py  # synthetic test resumes (PDF/DOCX) + ground truth
python evaluate.py      # writes eval_report.md
```

PDF export uses WeasyPrint when its system libraries (Pango) are installed. Otherwise (for example on
Windows) it automatically falls back to a pure-Python reportlab renderer with the same ATS-safe layout.

Optional upgrades (auto-detected, nothing to configure):
- `pip install sentence-transformers` -> dense embeddings (all-MiniLM-L6-v2) instead of TF-IDF.
- Run [Ollama](https://ollama.com) with `llama3` (`CQ_OLLAMA_MODEL`, `CQ_OLLAMA_URL`) -> LLM bullet rewrites
  instead of the rule-based rewriter.

## Pipeline -> code map

| Proposal step | Module | Notes |
|---|---|---|
| 1 Upload / 2 Parsing | `app/parser.py` | pdfplumber (+ automatic two-column detection), python-docx, TXT; CID/private-use bullet repair; section + entry + bullet segmentation |
| 3 Embedding & analysis | `app/embedder.py`, `app/skills.py` | per-skill matching: alias match, then cosine similarity of the skill phrase vs every resume sentence; prerequisite inference |
| Skill Tree | `app/skills.py`, `static/app.js` | 40-skill taxonomy with prerequisites; nodes unlocked / partial / locked; click -> evidence or learning path |
| Impact overlay | `app/impact.py` | verb strength, weak phrases, passive voice, quantified result, outcome words -> green / amber / red, live while typing |
| 4 Generative engine | `app/llm.py` | Ollama (Llama 3 / Mistral) if reachable, else rule-based; **number guard** replaces any invented figure with `[X]` |
| Time Machine | `app/timemachine.py` | goal parsing, prerequisite back-chaining, foundation-first yearly plan |
| 5 Export | `app/exporter.py`, `app/templates/resume.html` | Jinja2 -> WeasyPrint, single column, real text, standard headings |
| API / UI | `app/main.py`, `static/` | FastAPI + vanilla JS (no build step) |

## Design decisions worth knowing

- **Per-skill matching, not one whole-document vector.** A single resume-vs-JD cosine only yields one
  number; it cannot say *which* skill is missing. The whole-document score is still reported as the
  "match score".
- **No fabricated achievements.** Rewrites use neutral verbs and `[X]%`-style placeholders; the
  export reports how many placeholders are still unfilled.
- **Truthful keyword surfacing.** The optimized summary only lists JD-relevant skills that were already
  found in the student's own resume.

## Known limitations

- Two-column detection assumes a clear vertical gutter with no full-width lines crossing it (a name
  banner spanning both columns defeats it). Scanned PDFs need OCR (not included).
- `LlamaParse` from the proposal is not used (needs an external API key); pdfplumber covers the
  tested layouts.
- Skill taxonomy is hand-built (~40 skills, 4 role presets); skills outside it are not detected.
- Rule-based rewrites are intentionally conservative and sometimes bland; the LLM path gives better prose.
- Evaluation uses synthetic resumes; see `eval_report.md`. Run on real (anonymised) resumes before
  claiming accuracy.
