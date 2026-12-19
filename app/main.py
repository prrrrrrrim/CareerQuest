import os
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import pipeline
from .exporter import render_pdf, unresolved_placeholders
from .impact import score_bullet
from .llm import rewrite_bullet
from .parser import extract_text, parse_resume
from .skills import ROLE_PRESETS

BASE = os.path.dirname(os.path.dirname(__file__))
app = FastAPI(title="CareerQuest")
app.mount("/static", StaticFiles(directory=os.path.join(BASE, "static")), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(BASE, "static", "index.html"))


@app.get("/api/sample")
def sample():
    d = os.path.join(BASE, "data")
    read = lambda n: open(os.path.join(d, n), encoding="utf-8").read()
    return {"resume_text": read("sample_resume.txt"), "jd": read("sample_jd.txt"),
            "goal": "Senior AI Engineer in 5 years", "roles": list(ROLE_PRESETS)}


@app.get("/api/roles")
def roles():
    return list(ROLE_PRESETS)


@app.post("/api/analyze")
async def analyze(
    jd: str = Form(...),
    goal: str = Form(""),
    role: str = Form(""),
    resume_text: str = Form(""),
    file: Optional[UploadFile] = File(None),
):
    layout, pages, filename = "text", 1, "pasted text"
    if file is not None and file.filename:
        data = await file.read()
        try:
            text, layout, pages = extract_text(file.filename, data)
        except Exception as e:
            raise HTTPException(400, f"Could not read {file.filename}: {e}")
        filename = file.filename
    elif resume_text.strip():
        text = resume_text
    else:
        raise HTTPException(400, "Provide a resume file or paste resume text.")
    if not text.strip():
        raise HTTPException(422, "No text could be extracted (scanned PDF? try OCR or paste text).")
    if not jd.strip():
        raise HTTPException(400, "Paste the target job description.")
    resume = parse_resume(text)
    return pipeline.analyze(resume, jd, goal, role,
                            meta={"filename": filename, "layout": layout, "pages": pages,
                                  "chars": len(text)})


class ScoreReq(BaseModel):
    text: str


@app.post("/api/score")
def score(req: ScoreReq):
    return score_bullet(req.text)


class RewriteReq(BaseModel):
    text: str
    keywords: list[str] = []


@app.post("/api/rewrite")
def rewrite(req: RewriteReq):
    return rewrite_bullet(req.text, req.keywords)


class MatchReq(BaseModel):
    resume: dict
    jd: str
    role: str = ""


@app.post("/api/match")
def match(req: MatchReq):
    return pipeline.match_only(req.resume, req.jd, req.role)


class ExportReq(BaseModel):
    resume: dict
    template: str = "classic"


@app.post("/api/export")
def export(req: ExportReq):
    try:
        pdf = render_pdf(req.resume, req.template)
    except Exception as e:
        raise HTTPException(500, f"PDF rendering failed: {e}")
    left = unresolved_placeholders(req.resume)
    headers = {"Content-Disposition": 'attachment; filename="resume_ats.pdf"',
               "X-Unresolved-Placeholders": str(len(left))}
    return Response(pdf, media_type="application/pdf", headers=headers)
