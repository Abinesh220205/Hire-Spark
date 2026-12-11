import io
import os
import tempfile

_tmp = tempfile.mkdtemp()
# Set TEST_DATABASE_URL=postgresql+psycopg2://... to run the whole suite against PostgreSQL (needs an empty database).
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["SCHEDULER_ENABLED"] = "false"

import pytest  # noqa: E402
from docx import Document  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import seed  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User, UserProfile  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.database import SessionLocal  # noqa: E402

get_settings().upload_dir = __import__("pathlib").Path(_tmp) / "uploads"


HITS: list[tuple[str, str, int]] = []  # (method, path, status) -- used by test_zz_coverage
_orig_request = TestClient.request


def _recording_request(self, method, url, *a, **kw):
    r = _orig_request(self, method, url, *a, **kw)
    HITS.append((method.upper(), str(url).split("?")[0], r.status_code))
    return r


TestClient.request = _recording_request


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        seed.run()
        with SessionLocal() as db:
            admin = User(email="root@test.dev", full_name="Root", role=Role.admin, password_hash=hash_password("Password@123"))
            admin.profile = UserProfile()
            db.add(admin)
            for em, nm in (("priya@test.dev", "Priya Test"), ("karthik@test.dev", "Karthik Test")):
                u = User(email=em, full_name=nm, role=Role.job_seeker, password_hash=hash_password("Password@123"))
                u.profile = UserProfile()
                db.add(u)
            db.commit()
        yield c


_tokens: dict[str, dict] = {}


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    """Each test starts with empty rate-limit counters (limits themselves are still enforced inside a test)."""
    from app.routers.auth import limiter

    limiter.reset()
    yield


REAL_PASSWORDS = {"hr@novacore.dev": "Nova#Spark2026", "hr@brightpath.dev": "Bright#Spark2026", "hr@cloudmint.dev": "Cloud#Spark2026",
                  "hr@datavista.dev": "Data#Spark2026", "hr@pixelnest.dev": "Pixel#Spark2026", "candidate@hirespark.dev": "Spark#Seeker2026",
                  "admin@hirespark.dev": "Spark#Admin2026"}


def login(client, email, password=None):
    password = password or REAL_PASSWORDS.get(email, "Password@123")
    # cached: the real /auth/login endpoint is rate limited (10/min), which the tests respect
    if email not in _tokens:
        r = client.post("/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        _tokens[email] = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _tokens[email]


def make_resume(text: str) -> bytes:
    doc = Document()
    for line in text.split("\n"):
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


RESUME_TEXT = (
    "Abi Candidate\nB.E. Computer Science Engineering graduate.\n"
    "Skills: Python, FastAPI, PostgreSQL, SQLAlchemy, Redis, Docker, JWT, Git, REST APIs.\n"
    "Built an enterprise e-commerce backend and a job portal API with background tasks and file upload. "
    "Comfortable with SQL queries, data structures and writing automated tests for every endpoint."
)


def author_questions(client, rec, job_id: int, aptitude: int = 4) -> dict:
    """The platform never invents questions: give a job the recruiter-written paper every round needs."""
    for i in range(aptitude):
        r = client.post(f"/jobs/{job_id}/questions", headers=rec, json={
            "kind": "aptitude", "qtype": "mcq", "prompt": f"Which number is the largest: {i}, {i + 10}, {i + 5}, {i + 2}?",
            "options": [str(i), str(i + 10), str(i + 5), str(i + 2)], "correct_index": 1})
        assert r.status_code == 201, r.text
    prog = client.post(f"/jobs/{job_id}/questions", headers=rec, json={
        "kind": "technical", "qtype": "program", "difficulty": "easy", "prompt": "Read n and print n doubled.",
        "program_tests": [{"input": "4", "expected": "8"}, {"input": "5", "expected": "10"}]})
    assert prog.status_code == 201, prog.text
    cod = client.post(f"/jobs/{job_id}/questions", headers=rec, json={
        "kind": "technical", "qtype": "coding", "difficulty": "medium", "prompt": "Write triple(n) returning n times three.",
        "function_name": "triple", "test_cases": [{"args": [2], "expected": 6}], "reference_solution": "def triple(n):\n    return n*3\n"})
    assert cod.status_code == 201, cod.text
    for p in ("Describe how you would design a REST API for a job portal.", "Explain how you would debug a slow SQL query.",
              "Tell us about a project where you used Python and what you learned."):
        assert client.post(f"/recruiter/jobs/{job_id}/interview-questions", headers=rec, json={"prompt": p}).status_code == 201
    return {"aptitude": aptitude, "technical": 2, "ai_interview": 3}
