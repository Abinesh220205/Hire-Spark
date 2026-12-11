"""Resume validation + parsing (PDF / DOCX) with a transparent, rule-based extractor."""
import io
import re
from pathlib import Path

from fastapi import HTTPException, UploadFile

from ..config import get_settings

settings = get_settings()

# Canonical skill vocabulary with aliases. Extend freely.
SKILL_ALIASES: dict[str, list[str]] = {
    "Python": ["python"],
    "Java": ["java"],
    "JavaScript": ["javascript", "js", "ecmascript"],
    "TypeScript": ["typescript"],
    "SQL": ["sql", "mysql", "t-sql"],
    "PostgreSQL": ["postgresql", "postgres", "psql"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "FastAPI": ["fastapi"],
    "Django": ["django"],
    "Flask": ["flask"],
    "Spring Boot": ["spring boot", "springboot", "spring"],
    "React": ["react", "reactjs", "react.js"],
    "Node.js": ["node.js", "nodejs", "node"],
    "Docker": ["docker", "containers"],
    "Kubernetes": ["kubernetes", "k8s"],
    "AWS": ["aws", "amazon web services"],
    "Git": ["git", "github", "gitlab"],
    "REST APIs": ["rest", "restful", "rest api", "rest apis"],
    "SQLAlchemy": ["sqlalchemy"],
    "Celery": ["celery"],
    "JWT": ["jwt", "json web token"],
    "Machine Learning": ["machine learning", "ml"],
    "Deep Learning": ["deep learning"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "TensorFlow": ["tensorflow"],
    "PyTorch": ["pytorch"],
    "Data Structures": ["data structures", "dsa", "algorithms"],
    "Linux": ["linux", "unix", "bash"],
    "CI/CD": ["ci/cd", "cicd", "jenkins", "github actions"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3"],
    "Tailwind CSS": ["tailwind", "tailwindcss"],
    "C++": ["c++"],
    "C#": ["c#"],
    "Excel": ["excel"],
    "Power BI": ["power bi", "powerbi"],
    "Tableau": ["tableau"],
    "Microservices": ["microservices"],
    "GraphQL": ["graphql"],
    "Kafka": ["kafka"],
    "RabbitMQ": ["rabbitmq"],
}

DEGREE_LEVELS = [
    (4, [r"ph\.?d", "doctorate"]),
    (3, [r"m\.?tech", r"m\.?e\b", r"m\.?sc", r"mca", r"master", r"mba"]),
    (2, [r"b\.?e\b", r"b\.?tech", r"b\.?sc", r"bca", r"bachelor"]),
    (1, [r"diploma", r"polytechnic"]),
]


def validate_resume_upload(file: UploadFile, content: bytes) -> str:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in settings.allowed_resume_ext:
        raise HTTPException(400, "Resume must be a PDF or DOCX file")
    if len(content) == 0:
        raise HTTPException(400, "Uploaded file is empty")
    if len(content) > settings.max_resume_mb * 1024 * 1024:
        raise HTTPException(413, f"Resume must be smaller than {settings.max_resume_mb} MB")
    # magic-number check so a renamed .exe cannot masquerade as a resume
    if ext == ".pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(400, "File content is not a valid PDF")
    if ext == ".docx" and not content.startswith(b"PK"):
        raise HTTPException(400, "File content is not a valid DOCX")
    return ext


def extract_text(content: bytes, ext: str) -> str:
    try:
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(content))
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        from docx import Document

        doc = Document(io.BytesIO(content))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.extend(c.text for c in row.cells)
        return "\n".join(parts)
    except Exception as exc:  # corrupt file
        raise HTTPException(422, f"Could not read resume: {exc.__class__.__name__}") from exc


def find_skills(text: str) -> list[str]:
    low = text.lower()
    found = []
    for canonical, aliases in SKILL_ALIASES.items():
        for alias in aliases:
            pattern = r"(?<![\w+#.])" + re.escape(alias) + r"(?![\w+#])"
            if re.search(pattern, low):
                found.append(canonical)
                break
    return sorted(set(found))


def estimate_years_experience(text: str) -> float:
    years = [float(m) for m in re.findall(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)", text.lower())]
    return max(years) if years and max(years) < 40 else 0.0


def education_level(text: str) -> int:
    low = text.lower()
    for level, pats in DEGREE_LEVELS:
        if any(re.search(p, low) for p in pats):
            return level
    return 0


def parse_resume(text: str) -> dict:
    return {
        "skills": find_skills(text),
        "years_experience": estimate_years_experience(text),
        "education_level": education_level(text),
        "email": (re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text) or [None])[0],
        "word_count": len(text.split()),
    }
