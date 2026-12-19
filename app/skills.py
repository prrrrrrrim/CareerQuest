"""Skill taxonomy, JD skill extraction and Skill Tree construction.

Gap detection is per-skill (not one whole-document vector):
  1. lexical alias match in the resume            -> unlocked
  2. else semantic similarity of the skill phrase  -> unlocked / partial / locked
     against every resume sentence (embedding cosine)
  3. skills implied by an unlocked skill's prerequisites are inferred unlocked
"""
import re

from .embedder import get_embedder, split_sentences

# name: (category, aliases, prerequisites)
TAXONOMY = {
    "Python": ("Programming", ["python"], []),
    "Java": ("Programming", ["java"], []),
    "C++": ("Programming", ["c++"], []),
    "JavaScript": ("Programming", ["javascript", "node.js", "nodejs"], []),
    "TypeScript": ("Programming", ["typescript"], ["JavaScript"]),
    "React": ("Web", ["react", "react.js", "next.js"], ["JavaScript"]),
    "HTML/CSS": ("Web", ["html", "css", "tailwind"], []),
    "REST APIs": ("Web", ["rest api", "rest apis", "restful", "fastapi", "flask", "django", "apis"], []),
    "SQL": ("Data", ["sql", "mysql", "postgresql", "postgres", "sqlite"], []),
    "Excel": ("Data", ["excel", "spreadsheet", "spreadsheets", "google sheets"], []),
    "Pandas": ("Data", ["pandas"], ["Python"]),
    "NumPy": ("Data", ["numpy"], ["Python"]),
    "Statistics": ("Data", ["statistics", "statistical", "hypothesis test", "hypothesis testing", "regression analysis"], []),
    "Data visualization": ("Data", ["tableau", "power bi", "matplotlib", "seaborn", "data visualization", "dashboard", "dashboards"], []),
    "A/B testing": ("Data", ["a/b test", "a/b testing", "ab testing", "experimentation"], ["Statistics"]),
    "ETL / data pipelines": ("Data", ["etl", "airflow", "data pipeline", "data pipelines", "dbt"], ["SQL", "Python"]),
    "Big data": ("Data", ["pyspark", "spark", "hadoop", "kafka", "big data"], ["ETL / data pipelines"]),
    "Databases (NoSQL)": ("Data", ["mongodb", "redis", "nosql", "cassandra"], ["SQL"]),
    "Machine learning": ("AI", ["machine learning", "scikit-learn", "sklearn", "xgboost", "random forest", "classification model"], ["Python", "Statistics"]),
    "Deep learning": ("AI", ["deep learning", "pytorch", "tensorflow", "neural network", "neural networks", "keras"], ["Machine learning"]),
    "NLP": ("AI", ["nlp", "natural language processing", "bert", "text mining", "sentiment analysis"], ["Deep learning"]),
    "LLMs": ("AI", ["llm", "llms", "large language model", "large language models", "langchain", "prompt engineering", "rag", "retrieval-augmented", "ollama"], ["NLP"]),
    "MLOps": ("AI", ["mlops", "mlflow", "model deployment", "kubeflow", "model serving"], ["Machine learning", "Docker"]),
    "Linux": ("Infrastructure", ["linux", "bash", "shell scripting", "unix"], []),
    "Git": ("Infrastructure", ["git", "github", "gitlab", "version control"], []),
    "Docker": ("Infrastructure", ["docker", "containers", "containerization"], ["Linux"]),
    "Kubernetes": ("Infrastructure", ["kubernetes", "k8s"], ["Docker"]),
    "Cloud (AWS)": ("Infrastructure", ["aws", "amazon web services", "ec2", "s3", "gcp", "google cloud", "azure"], ["Linux"]),
    "CI/CD": ("Infrastructure", ["ci/cd", "github actions", "jenkins", "continuous integration"], ["Git"]),
    "Testing": ("Engineering", ["unit test", "unit tests", "unit testing", "pytest", "jest", "tdd", "test automation"], []),
    "Data structures & algorithms": ("Engineering", ["data structures", "algorithms", "leetcode"], []),
    "System design": ("Engineering", ["system design", "microservices", "distributed systems", "scalable systems"], ["REST APIs"]),
    "Product management": ("Product", ["product management", "product manager", "product roadmap", "roadmap", "prd", "backlog", "product strategy"], []),
    "Agile/Scrum": ("Product", ["agile", "scrum", "sprint", "sprints", "kanban"], []),
    "User research": ("Product", ["user research", "user interviews", "usability", "user stories", "personas"], []),
    "Metrics & analytics": ("Product", ["kpi", "kpis", "funnel", "retention", "google analytics", "mixpanel", "product metrics"], ["Statistics"]),
    "Stakeholder management": ("Product", ["stakeholder", "stakeholders", "cross-functional"], []),
    "Figma/Wireframing": ("Product", ["figma", "wireframe", "wireframes", "wireframing", "prototype", "prototyping"], []),
    "Project management": ("Product", ["project management", "jira", "gantt"], []),
    "Communication": ("Soft skills", ["communication", "presentation skills", "public speaking", "storytelling"], []),
}

ROLE_PRESETS = {
    "Software Engineer": ["Python", "Java", "Data structures & algorithms", "Git", "REST APIs", "SQL",
                          "Docker", "CI/CD", "Testing", "System design"],
    "Data Analyst": ["SQL", "Excel", "Python", "Pandas", "Data visualization", "Statistics",
                     "A/B testing", "Communication"],
    "Product Manager": ["Product management", "User research", "Agile/Scrum", "Metrics & analytics",
                        "A/B testing", "Stakeholder management", "SQL", "Figma/Wireframing"],
    "AI Engineer": ["Python", "Machine learning", "Deep learning", "NLP", "LLMs", "Docker",
                    "MLOps", "Cloud (AWS)", "Git"],
}

LEARN = {
    "Python": ["Finish a structured Python course (functions, classes, files)", "Solve 30 small problems and publish them on GitHub", "Build one script that automates a real task and note the time saved"],
    "SQL": ["Learn SELECT / JOIN / GROUP BY / window functions", "Practise on a public dataset (e.g. a sample sales database)", "Write a query-based analysis and report one measurable finding"],
    "Pandas": ["Work through the pandas user guide (groupby, merge, pivot)", "Clean one messy public dataset end to end", "Publish the notebook and add a bullet with rows processed / time saved"],
    "Statistics": ["Review descriptive stats, distributions, confidence intervals", "Run a hypothesis test on a real dataset", "Explain the result in two plain sentences for a non-technical reader"],
    "Machine learning": ["Learn supervised learning basics with scikit-learn", "Train, validate and compare 3 models on a Kaggle-style dataset", "Add the project with its metric (e.g. F1 / RMSE) to your resume"],
    "Deep learning": ["Complete a PyTorch or TensorFlow tutorial series", "Fine-tune a small pretrained model on your own dataset", "Report accuracy and training time in a resume bullet"],
    "NLP": ["Learn tokenisation, embeddings and transformers", "Build a text classifier or semantic search demo", "Report the evaluation metric on a held-out set"],
    "LLMs": ["Learn prompt design and retrieval-augmented generation", "Build a small RAG app over your own documents", "Measure answer quality on 20 test questions and report it"],
    "MLOps": ["Learn experiment tracking (MLflow) and model packaging", "Serve a model behind a FastAPI endpoint in a container", "Add latency / throughput numbers to your resume bullet"],
    "Docker": ["Containerise one of your existing projects", "Write a docker-compose file with an app + database", "Mention the reproducible setup in the project bullet"],
    "Kubernetes": ["Learn pods, deployments and services with a local cluster", "Deploy your Dockerised app", "Document the deployment in the README"],
    "Cloud (AWS)": ["Follow a cloud practitioner learning path", "Deploy a small app (compute + storage)", "Note the service names and monthly cost in the project"],
    "Git": ["Learn branching, rebasing and pull requests", "Contribute a small fix to an open-source repo", "Link your GitHub on the resume"],
    "Data visualization": ["Learn one BI tool (Tableau / Power BI) or matplotlib", "Build a dashboard from a public dataset", "Describe who would use it and the decision it supports"],
    "A/B testing": ["Study sample size, p-values and test duration", "Simulate an A/B test in Python", "Summarise the lift and confidence in one bullet"],
    "Excel": ["Master pivot tables, lookups and conditional formulas", "Rebuild a small report end to end", "Quantify the hours saved"],
    "Agile/Scrum": ["Read the Scrum guide and run a mock sprint", "Track a personal or team project on a Kanban board", "Mention team size and sprint cadence"],
    "User research": ["Learn interview and survey basics", "Interview 5 users about a problem and synthesise themes", "Turn findings into 3 prioritised user stories"],
    "Product management": ["Study product discovery and prioritisation frameworks", "Write a one-page PRD for an app idea", "Add the PRD and outcome metric to your portfolio"],
    "Metrics & analytics": ["Learn funnel, retention and cohort analysis", "Analyse a public product dataset", "Define a north-star metric and justify it"],
    "System design": ["Study caching, queues and database scaling", "Design a URL shortener on paper, then implement it", "State requests/second handled in your bullet"],
    "Data structures & algorithms": ["Review arrays, hashing, trees and graphs", "Solve 50 curated interview problems", "Mention platforms and problem count only if you can back it up"],
    "Testing": ["Learn a testing framework (pytest / Jest)", "Add tests to an existing project", "Report test coverage in the bullet"],
    "CI/CD": ["Create a GitHub Actions workflow that runs tests", "Add automatic deployment", "Note the reduction in manual release time"],
    "REST APIs": ["Learn HTTP semantics and REST design", "Build a CRUD API with FastAPI or Flask", "Document it with OpenAPI and add request volume or latency"],
}


def learning_path(skill: str):
    if skill in LEARN:
        return LEARN[skill]
    return [f"Learn the fundamentals of {skill}", f"Build a small project that uses {skill}",
            "Add a quantified bullet about it (what you built, how much, what improved)"]


def _alias_rx(alias: str):
    return re.compile(r"(?<![A-Za-z0-9+#])" + re.escape(alias) + r"(?![A-Za-z0-9#])", re.I)


_RX = {s: [(_alias_rx(a), a) for a in aliases] for s, (_, aliases, _) in TAXONOMY.items()}


def extract_skills(text: str) -> dict:
    """skill -> {count, aliases[]} for every taxonomy skill mentioned in text."""
    found = {}
    for skill, rxs in _RX.items():
        count, hits = 0, []
        for rx, alias in rxs:
            n = len(rx.findall(text))
            if n:
                count += n
                hits.append(alias)
        if count:
            found[skill] = {"count": count, "aliases": hits}
    return found


def _closure(skills):
    """Skills plus all of their prerequisites."""
    seen, stack = set(), list(skills)
    while stack:
        s = stack.pop()
        if s in seen or s not in TAXONOMY:
            continue
        seen.add(s)
        stack.extend(TAXONOMY[s][2])
    return seen


def _depths(nodes):
    memo = {}

    def d(s):
        if s in memo:
            return memo[s]
        pre = [p for p in TAXONOMY[s][2] if p in nodes]
        memo[s] = 0 if not pre else 1 + max(d(p) for p in pre)
        return memo[s]

    return {s: d(s) for s in nodes}


def build_skill_tree(resume_text: str, jd_text: str, role: str = ""):
    emb = get_embedder()
    jd_skills = extract_skills(jd_text)
    required = [s for s, _ in sorted(jd_skills.items(), key=lambda kv: -kv[1]["count"])]
    source = "job description"
    if len(required) < 4 and role in ROLE_PRESETS:
        for s in ROLE_PRESETS[role]:
            if s not in required:
                required.append(s)
        source = "job description + role preset"
    required = required[:14]

    nodes = _closure(required)
    resume_skills = extract_skills(resume_text)
    sentences = split_sentences(resume_text)

    status, score, evidence = {}, {}, {}
    for s in nodes:
        if s in resume_skills:
            status[s], score[s] = "unlocked", 1.0
            alias = resume_skills[s]["aliases"][0]
            rx = _alias_rx(alias)
            evidence[s] = next((t for t in sentences if rx.search(t)), "")
        else:
            status[s], score[s], evidence[s] = "locked", 0.0, ""

    # semantic pass for skills with no literal mention
    pending = [s for s in nodes if status[s] == "locked"]
    if pending and sentences:
        queries = [s + " " + " ".join(TAXONOMY[s][1]) for s in pending]
        sim = emb.sim(queries, sentences)
        for i, s in enumerate(pending):
            j = int(sim[i].argmax())
            v = float(sim[i, j])
            score[s] = round(v, 3)
            if v >= emb.unlock_thr:
                status[s], evidence[s] = "unlocked", sentences[j]
            elif v >= emb.partial_thr:
                status[s], evidence[s] = "partial", sentences[j]

    # inference: a mastered skill implies its prerequisites
    changed = True
    inferred = set()
    while changed:
        changed = False
        for s in nodes:
            if status[s] == "unlocked":
                for p in TAXONOMY[s][2]:
                    if p in nodes and status[p] != "unlocked":
                        status[p] = "unlocked"
                        inferred.add(p)
                        evidence[p] = f"Implied by {s}"
                        changed = True

    depth = _depths(nodes)
    out = []
    for s in sorted(nodes, key=lambda x: (depth[x], x)):
        out.append({
            "id": s, "name": s, "category": TAXONOMY[s][0],
            "required": s in required, "status": status[s],
            "score": score[s], "evidence": evidence[s], "inferred": s in inferred,
            "prereqs": [p for p in TAXONOMY[s][2] if p in nodes],
            "depth": depth[s],
            "path": learning_path(s),
            "jd_mentions": jd_skills.get(s, {}).get("count", 0),
        })
    req_nodes = [n for n in out if n["required"]]
    return {
        "nodes": out,
        "source": source,
        "unlocked": sum(1 for n in req_nodes if n["status"] == "unlocked"),
        "partial": sum(1 for n in req_nodes if n["status"] == "partial"),
        "required_total": len(req_nodes),
        "missing": [n["name"] for n in req_nodes if n["status"] != "unlocked"],
        "have": [n["name"] for n in req_nodes if n["status"] == "unlocked"],
        "have_direct": [n["name"] for n in req_nodes if n["status"] == "unlocked" and not n["inferred"]],
        "embedder": emb.backend,
    }
