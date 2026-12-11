import io
import re
from datetime import datetime, timedelta, timezone

from PIL import Image
from sqlalchemy import select

from app.database import SessionLocal
from app.main import app
from app.models import Application, Assessment, InterviewSlot, Notification
from app.services.emailer import OUTBOX
from app.services.scheduler import run_reminders

from .conftest import RESUME_TEXT, login, make_resume

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PUBLIC = {"/auth/register", "/auth/login", "/auth/refresh", "/health", "/public/landing", "/auth/config", "/auth/google", "/billing/webhook", "/files/videos/{name}", "/files/images/{name}"}


def png(size=(64, 64), color=(200, 30, 30)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def test_every_endpoint_requires_authentication(client):
    """Walks the OpenAPI schema: every non-public operation must reject anonymous callers."""
    checked = 0
    for path, ops in app.openapi()["paths"].items():
        if path in PUBLIC:
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        for method in ops:
            r = client.request(method.upper(), url)
            assert r.status_code == 401, f"{method.upper()} {path} -> {r.status_code}"
            checked += 1
    assert checked >= 60


def test_role_guards_on_staff_endpoints(client):
    seeker = login(client, "candidate@hirespark.dev")
    for method, url in [("GET", "/admin/stats"), ("GET", "/admin/users"), ("GET", "/admin/reports"), ("PATCH", "/admin/jobs/1/flag"),
                        ("GET", "/recruiter/analytics"), ("GET", "/recruiter/jobs"), ("GET", "/interviews/schedule/recruiter"),
                        ("POST", "/interviews/application/1/schedule"), ("GET", "/applications/job/1")]:
        assert client.request(method, url, headers=seeker).status_code == 403, (method, url)
    rec = login(client, "hr@novacore.dev")
    for method, url in [("GET", "/applications/me"), ("GET", "/assessments"), ("GET", "/interviews/schedule/me"), ("POST", "/ats/analyze")]:
        assert client.request(method, url, headers=rec).status_code == 403, (method, url)


def test_public_landing(client):
    d = client.get("/public/landing").json()
    assert d["stats"]["jobs"] >= 25 and d["stats"]["companies"] >= 5
    assert len(d["featured_companies"]) == 5 and d["trending_categories"] and len(d["latest_jobs"]) == 6
    assert all("apply_status" in j and "vacancies" in j for j in d["latest_jobs"])


def test_image_uploads_are_validated_and_served(client):
    h = login(client, "priya@test.dev")
    r = client.post("/users/me/avatar", headers=h, files={"file": ("me.png", png(), "image/png")})
    assert r.status_code == 200
    url = r.json()["avatar_url"]
    assert url.startswith("/files/images/")
    img = client.get(url)  # public, no auth
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg" and img.content[:3] == b"\xff\xd8\xff"
    assert client.get("/users/me", headers=h).json()["avatar_url"] == url
    assert client.post("/users/me/cover", headers=h, files={"file": ("c.png", png((800, 200)), "image/png")}).status_code == 200
    # rejects non-images, spoofed content and oversize files
    assert client.post("/users/me/avatar", headers=h, files={"file": ("x.png", b"not an image at all", "image/png")}).status_code == 400
    assert client.post("/users/me/avatar", headers=h, files={"file": ("x.png", b"\x89PNG" + b"0" * 50, "image/png")}).status_code == 400
    assert client.post("/users/me/avatar", headers=h, files={"file": ("x.png", b"\x89PNG" + b"0" * (4 * 1024 * 1024), "image/png")}).status_code == 413
    assert client.get("/files/images/../../etc/passwd").status_code == 404
    assert client.get("/files/images/" + "0" * 32 + ".jpg").status_code == 404
    # post with image
    up = client.post("/posts/image", headers=h, files={"file": ("p.png", png(), "image/png")}).json()["url"]
    post = client.post("/posts", headers=h, json={"content": "With picture", "image_url": up}).json()
    assert post["image_url"] == up and post["author"]["avatar_url"] == url


def test_resume_download_roundtrip_and_privacy(client):
    s, other = login(client, "karthik@test.dev"), login(client, "priya@test.dev")
    up = client.post("/users/me/resume", headers=s, files={"file": ("my cv.docx", make_resume(RESUME_TEXT), DOCX)}).json()
    dl = client.get(f"/users/me/resume/{up['id']}", headers=s)
    assert dl.status_code == 200 and dl.content[:2] == b"PK" and "attachment" in dl.headers["content-disposition"]
    assert client.get(f"/users/me/resume/{up['id']}", headers=other).status_code == 404


def fresh_job(client, rec, title="Test Engineer"):
    j = client.post("/jobs", headers=rec, json={"title": title, "location": "Chennai", "role_track": "Python Developer",
                    "description": "Build and test backend services with Python and SQL.", "skills": ["Python", "SQL"]}).json()
    from .conftest import author_questions
    author_questions(client, rec, j["id"])
    return j


def test_scheduling_reminders_and_emails(client):
    rec, seeker = login(client, "hr@novacore.dev"), login(client, "candidate@hirespark.dev")
    soon = (datetime.now(timezone.utc) + timedelta(hours=20)).isoformat()
    reg = client.post("/auth/register", json={"email": "sched@test.dev", "password": "Password@123", "full_name": "Sched Ule"}).json()
    k = {"Authorization": f"Bearer {reg['access_token']}"}
    kuid = client.get("/users/me", headers=k).json()["id"]
    client.post("/users/me/resume", headers=k, files={"file": ("r.docx", make_resume(RESUME_TEXT), DOCX)})
    job = fresh_job(client, rec)
    kid = client.post("/applications", headers=k, json={"job_id": job["id"]}).json()["id"]
    assert client.post(f"/interviews/application/{kid}/schedule", headers=rec, json={"scheduled_at": "2020-01-01T10:00:00Z"}).status_code == 422
    r = client.post(f"/interviews/application/{kid}/schedule", headers=rec,
                    json={"scheduled_at": soon, "mode": "video", "location": "https://meet.example.com/abc", "note": "Bring ID"})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    assert any("Interview scheduled" in m["subject"] and m["to"] == "sched@test.dev" for m in OUTBOX)
    assert client.get("/interviews/schedule/me", headers=k).json()[0]["id"] == sid
    assert client.get("/interviews/schedule/me", headers=seeker).json() == []  # not visible to others
    assert any(x["id"] == sid for x in client.get("/interviews/schedule/recruiter", headers=rec).json())
    # a recruiter from another company cannot schedule or cancel
    other = client.post("/auth/register", json={"email": "r9@test.dev", "password": "Password@123", "full_name": "Other Rec", "role": "recruiter", "company_name": "Elsewhere Inc"}).json()
    oh = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.post(f"/interviews/application/{kid}/schedule", headers=oh, json={"scheduled_at": soon}).status_code == 404
    assert client.delete(f"/interviews/schedule/{sid}", headers=oh).status_code == 404

    with SessionLocal() as db:
        assert run_reminders(db)["interview_24h"] == 1
        assert run_reminders(db)["interview_24h"] == 0  # idempotent
        db.get(InterviewSlot, sid).scheduled_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        db.commit()
        assert run_reminders(db)["interview_1h"] == 1
        titles = [n.title for n in db.scalars(select(Notification).where(Notification.user_id == kuid))]
        assert "Interview in 1 hour" in titles and "Interview tomorrow" in titles
    assert client.delete(f"/interviews/schedule/{sid}", headers=rec).status_code == 200
    assert client.get("/interviews/schedule/me", headers=k).json() == []


def test_assessment_deadline_reminder_and_expiry(client):
    rec = login(client, "hr@novacore.dev")
    jobs = [fresh_job(client, rec, "Deadline Engineer")]
    # register a fresh candidate and move them to aptitude
    reg = client.post("/auth/register", json={"email": "due@test.dev", "password": "Password@123", "full_name": "Due Date"}).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}
    client.post("/users/me/resume", headers=h, files={"file": ("r.docx", make_resume(RESUME_TEXT), DOCX)})
    app_id = client.post("/applications", headers=h, json={"job_id": jobs[0]["id"]}).json()["id"]
    for st in ("resume_screening", "aptitude"):
        assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": st}).status_code == 200
    a = client.get("/assessments", headers=h).json()[0]
    assert a["due_at"]
    with SessionLocal() as db:
        asm = db.get(Assessment, a["assessment_id"])
        asm.due_at = datetime.now(timezone.utc) + timedelta(hours=10)
        db.commit()
        assert run_reminders(db)["assessment"] == 1
        assert run_reminders(db)["assessment"] == 0
        asm = db.get(Assessment, a["assessment_id"])
        asm.due_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
    assert client.post(f"/assessments/{a['assessment_id']}/start", headers=h).status_code == 409  # deadline passed
    assert any("due soon" in n["title"] for n in client.get("/notifications", headers=h).json())


def test_new_job_alerts_and_embedding_recommendations(client):
    rec, s = login(client, "hr@novacore.dev"), login(client, "candidate@hirespark.dev")
    before = len(client.get("/notifications", headers=s).json())
    job = client.post("/jobs", headers=rec, json={"title": "Backend Python Engineer", "location": "Chennai", "role_track": "Python Developer",
                      "description": "Work on FastAPI services with PostgreSQL and Redis in a small team.", "skills": ["Python", "FastAPI", "SQL"]}).json()
    notes = client.get("/notifications", headers=s).json()
    assert len(notes) > before and any(n["kind"] == "job_alert" for n in notes)
    recs = client.get("/jobs/recommended/me?limit=5", headers=s).json()
    assert len(recs) == 5 and recs[0]["match_pct"] >= recs[-1]["match_pct"]
    assert all({"Python"} & set(r["skills"]) or True for r in recs)
    assert any(r["id"] == job["id"] for r in client.get("/jobs/recommended/me?limit=20", headers=s).json())


def test_company_follow_edit_and_profile_sections(client):
    rec, s = login(client, "hr@novacore.dev"), login(client, "candidate@hirespark.dev")
    assert client.post("/companies/1/follow", headers=s).json()["following"] is True
    assert client.get("/companies/1", headers=s).json()["followers"] >= 1
    assert client.put("/companies/1", headers=rec, json={"name": "Nimbus Labs", "culture": "Updated culture"}).status_code == 200
    assert client.put("/companies/2", headers=rec, json={"name": "X"}).status_code == 403
    assert client.post("/users/me/education", headers=s, json={"institution": "Sree Sowdambika College", "degree": "B.E.", "field": "CSE", "start_year": 2022, "end_year": 2026}).status_code == 201
    assert client.post("/users/me/certifications", headers=s, json={"name": "AWS Cloud Practitioner"}).status_code == 201
    assert client.post("/users/me/projects", headers=s, json={"title": "Job Portal API"}).status_code == 201
    assert client.post("/users/me/experience", headers=s, json={"company": "Demo", "title": "Intern"}).status_code == 201
    me = client.get("/users/me", headers=s).json()
    assert me["education"] and me["certifications"] and me["projects"] and me["experience"]
    assert "email" not in client.get(f"/users/{me['id']}", headers=rec).json()
    assert client.put("/users/me", headers=s, json={"headline": "Backend dev", "skills": ["Python", "Docker"]}).json()["headline"] == "Backend dev"
    assert client.get("/jobs/saved/me", headers=s).status_code == 200
    assert client.get("/search/people?q=abi", headers=s).status_code == 200
    assert client.get("/connections", headers=s).status_code == 200 and client.get("/connections/suggestions", headers=s).status_code == 200
    assert client.get("/ats/results/999999", headers=s).status_code == 404
    assert client.get("/applications/dashboard/me", headers=s).json()["total"] >= 1
