"""Generate synthetic test resumes (PDF + DOCX) with known ground truth.

4 profiles x 2 layouts (single column, two-column sidebar) = 8 PDFs, plus 4 DOCX files.
Output: data/samples/*.pdf|docx|json and data/jds/<role>.txt
"""
import json
import os

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

OUT = os.path.join(os.path.dirname(__file__), "data", "samples")
JD_OUT = os.path.join(os.path.dirname(__file__), "data", "jds")

PROFILES = {
    "data_analyst": {
        "role": "Data Analyst", "name": "Alex Wu", "email": "alex.wu@example.com", "phone": "+886 900 111 222",
        "education": ["National Chiao Tung University, B.S. Statistics | Sep 2022 - Jun 2026"],
        "experience": [
            ("Business Analyst Intern, Example Bank | Jul 2025 - Sep 2025", [
                "Responsible for weekly reports for the credit team",
                "Built Tableau dashboards that tracked 15 KPIs across 4 branches",
                "Automated Excel reconciliation with Python, saving 6 hours per week",
                "Helped with various data tasks"]),
        ],
        "projects": [
            ("Customer Churn Analysis", [
                "Analyzed 20,000 customer records with SQL and pandas to find the top churn drivers",
                "Was involved in presenting findings to classmates"]),
        ],
        "skills": ["Languages: Python, SQL, R", "Tools: Excel, Tableau, Git"],
        "jd": "Data Analyst. Analyze data with SQL, Python and Excel. Build dashboards in Tableau or Power BI. "
              "Apply statistics and A/B testing to support decisions. Communicate findings to stakeholders. "
              "Requirements: strong SQL, Excel, Python, pandas, data visualization, statistics, communication skills.",
    },
    "software_engineer": {
        "role": "Software Engineer", "name": "Jordan Lin", "email": "jordan.lin@example.com", "phone": "+886 922 333 444",
        "education": ["National Cheng Kung University, B.S. Computer Science | Sep 2022 - Jun 2026"],
        "experience": [
            ("Backend Intern, Example Cloud | Jul 2025 - Sep 2025", [
                "Developed REST APIs in Python and FastAPI serving 200 requests per second",
                "Worked on bug fixes and code reviews",
                "Reduced test run time by 35% by parallelizing unit tests with pytest",
                "Responsible for team documentation"]),
        ],
        "projects": [
            ("Chat Server", [
                "Designed a websocket chat server in Java supporting 500 concurrent users",
                "Assisted with deployment using Docker"]),
        ],
        "skills": ["Languages: Python, Java, JavaScript, SQL", "Tools: Git, Docker, Linux, GitHub Actions"],
        "jd": "Software Engineer. Build and maintain backend services using Python or Java, REST APIs and SQL databases. "
              "Write unit tests, use Git and CI/CD, containerize with Docker. Strong data structures and algorithms. "
              "Experience with system design, microservices and Linux is a plus.",
    },
    "product_manager": {
        "role": "Product Manager", "name": "Sam Huang", "email": "sam.huang@example.com", "phone": "+886 933 555 666",
        "education": ["National Taiwan University, B.A. Business Administration | Sep 2022 - Jun 2026"],
        "experience": [
            ("Product Intern, Example App | Jun 2025 - Aug 2025", [
                "Responsible for backlog grooming and sprint meetings",
                "Conducted 12 user interviews that shaped the onboarding redesign, lifting activation by 9%",
                "Wrote user stories and prioritized the roadmap with engineering",
                "Helped with analytics reports"]),
        ],
        "projects": [
            ("Campus Food App", [
                "Led a team of 5 to prototype wireframes in Figma and test them with 30 students",
                "Was part of the launch planning"]),
        ],
        "skills": ["Product: Agile, Scrum, Jira, Figma", "Analytics: SQL, Google Analytics, Excel"],
        "jd": "Product Manager. Own the product roadmap and backlog, run agile sprints, and write PRDs. "
              "Conduct user research and usability tests, define KPIs and funnel metrics, run A/B tests. "
              "Manage stakeholders and cross-functional teams. SQL and Figma are a plus.",
    },
    "ai_engineer": {
        "role": "AI Engineer", "name": "Casey Tsai", "email": "casey.tsai@example.com", "phone": "+886 955 777 888",
        "education": ["National Tsing Hua University, M.S. Computer Science | Sep 2024 - Jun 2026"],
        "experience": [
            ("ML Intern, Example AI Lab | Jul 2025 - Sep 2025", [
                "Fine-tuned a BERT model for sentiment analysis, improving F1 from 0.71 to 0.83",
                "Worked on data labeling and evaluation scripts",
                "Responsible for experiment tracking",
                "Deployed a PyTorch model behind a FastAPI endpoint with Docker"]),
        ],
        "projects": [
            ("Document Q&A", [
                "Built a retrieval-augmented generation (RAG) demo with LangChain over 500 PDF pages",
                "Helped with prompt tests"]),
        ],
        "skills": ["Languages: Python, SQL", "ML: PyTorch, scikit-learn, Hugging Face, MLflow, Docker, AWS"],
        "jd": "AI Engineer. Train and deploy machine learning and deep learning models with Python and PyTorch. "
              "Work on NLP and large language models (LLMs) including RAG. Use Docker, MLflow and AWS for MLOps. "
              "Strong statistics, SQL and Git. Communicate results to stakeholders.",
    },
}


def _truth(p):
    return {
        "name": p["name"],
        "education": [h for h in p["education"]],
        "experience": [{"heading": h, "bullets": b} for h, b in p["experience"]],
        "projects": [{"heading": h, "bullets": b} for h, b in p["projects"]],
        "skills": p["skills"],
    }


class Writer:
    def __init__(self, c, x, top, width):
        self.c, self.x, self.y, self.w = c, x, top, width

    def line(self, text, font="Helvetica", size=10, lead=13, indent=0, bullet=False):
        c = self.c
        c.setFont(font, size)
        prefix = "• " if bullet else ""
        lines = simpleSplit(prefix + text, font, size, self.w - indent)
        for i, ln in enumerate(lines):
            c.drawString(self.x + indent + (8 if bullet and i > 0 else 0), self.y, ln)
            self.y -= lead

    def heading(self, text):
        self.y -= 6
        self.line(text.upper(), "Helvetica-Bold", 11, 15)

    def block(self, p, which):
        if which in ("exp", "all"):
            self.heading("Experience")
            for h, bs in p["experience"]:
                self.line(h, "Helvetica-Bold", 10)
                for b in bs:
                    self.line(b, bullet=True, indent=6)
            self.heading("Projects")
            for h, bs in p["projects"]:
                self.line(h, "Helvetica-Bold", 10)
                for b in bs:
                    self.line(b, bullet=True, indent=6)
        if which in ("side", "all"):
            self.heading("Education")
            for e in p["education"]:
                self.line(e)
            self.heading("Skills")
            for s in p["skills"]:
                self.line(s)


def make_pdf(key, p, layout):
    path = os.path.join(OUT, f"{key}_{layout}.pdf")
    c = canvas.Canvas(path, pagesize=A4)
    W, H = A4
    if layout == "single":
        w = Writer(c, 50, H - 60, W - 100)
        w.line(p["name"], "Helvetica-Bold", 20, 24)
        w.line(f"{p['email']} | {p['phone']}")
        w.block(p, "all")
    else:  # sidebar: contact + education + skills on the left, experience on the right
        left = Writer(c, 36, H - 60, 150)
        left.line(p["name"], "Helvetica-Bold", 16, 20)
        left.line(p["email"], size=8.5, lead=11)
        left.line(p["phone"], size=8.5, lead=11)
        left.block(p, "side")
        right = Writer(c, 230, H - 60, W - 230 - 36)
        right.block(p, "exp")
    c.save()
    return path


def make_docx(key, p):
    import docx

    d = docx.Document()
    d.add_paragraph(p["name"])
    d.add_paragraph(f"{p['email']} | {p['phone']}")
    d.add_paragraph("EXPERIENCE")
    for h, bs in p["experience"]:
        d.add_paragraph(h)
        for b in bs:
            d.add_paragraph("• " + b)
    d.add_paragraph("PROJECTS")
    for h, bs in p["projects"]:
        d.add_paragraph(h)
        for b in bs:
            d.add_paragraph("• " + b)
    d.add_paragraph("EDUCATION")
    for e in p["education"]:
        d.add_paragraph(e)
    d.add_paragraph("SKILLS")
    for s in p["skills"]:
        d.add_paragraph(s)
    path = os.path.join(OUT, f"{key}_docx.docx")
    d.save(path)
    return path


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(JD_OUT, exist_ok=True)
    for key, p in PROFILES.items():
        for layout in ("single", "twocol"):
            make_pdf(key, p, layout)
        make_docx(key, p)
        with open(os.path.join(OUT, f"{key}.json"), "w", encoding="utf-8") as f:
            json.dump({**_truth(p), "role": p["role"]}, f, indent=2, ensure_ascii=False)
        with open(os.path.join(JD_OUT, f"{key}.txt"), "w", encoding="utf-8") as f:
            f.write(p["jd"])
    print("generated", len(os.listdir(OUT)), "files in", OUT)
