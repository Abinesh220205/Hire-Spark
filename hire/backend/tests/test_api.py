import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Question
from app.services import code_runner
from app.services.ats import score_resume
from app.services.question_bank import QUANT, LOGICAL_GEN
import random

from .conftest import RESUME_TEXT, login, make_resume

DOCX = ("resume.docx", None, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")


def H(client, email):
    return login(client, email)


def correct_answers(attempt_questions):
    """Look up answers straight from the DB (the API never exposes them before submission)."""
    out = []
    with SessionLocal() as db:
        for q in attempt_questions:
            row = db.get(Question, q["id"])
            if row.qtype == "mcq":
                out.append({"question_id": row.id, "answer": str(row.correct_index)})
    return out


# ---------------- auth ----------------
def test_register_login_refresh(client):
    r = client.post("/auth/register", json={"email": "new@test.dev", "password": "Password@123", "full_name": "New User"})
    assert r.status_code == 201
    assert client.post("/auth/register", json={"email": "new@test.dev", "password": "Password@123", "full_name": "New User"}).status_code == 409
    assert client.post("/auth/register", json={"email": "x@test.dev", "password": "short", "full_name": "X Y"}).status_code == 422
    assert client.post("/auth/register", json={"email": "adm@test.dev", "password": "Password@123", "full_name": "Ad Min", "role": "admin"}).status_code == 403
    assert client.post("/auth/register", json={"email": "rec2@test.dev", "password": "Password@123", "full_name": "Rec Two", "role": "recruiter"}).status_code == 422
    assert client.post("/auth/login", json={"email": "new@test.dev", "password": "wrong-password"}).status_code == 401
    refresh = r.json()["refresh_token"]
    assert client.post("/auth/refresh", json={"refresh_token": refresh}).status_code == 200
    # an access token must not work as a refresh token and vice-versa
    assert client.post("/auth/refresh", json={"refresh_token": r.json()["access_token"]}).status_code == 401
    assert client.get("/users/me", headers={"Authorization": f"Bearer {refresh}"}).status_code == 401
    assert client.get("/users/me").status_code == 401


# ---------------- seed data ----------------
def test_sample_data_and_search(client):
    h = H(client, "candidate@hirespark.dev")
    page = client.get("/jobs?page_size=50", headers=h).json()
    assert page["total"] >= 25  # 25 seeded jobs (other tests may add more)
    assert all(not j["is_sample"] for j in page["items"] if j["company"]["name"] in {"Novacore Technologies", "Brightpath Software"})
    assert len(client.get("/companies", headers=h).json()) >= 5
    assert client.get("/jobs?q=data analyst", headers=h).json()["total"] > 0
    assert client.get("/jobs?work_mode=remote&skills=Python", headers=h).status_code == 200
    r = client.get("/jobs?sort=salary_high&page_size=3", headers=h).json()["items"]
    assert r[0]["salary_max"] >= r[1]["salary_max"]


# ---------------- RBAC ----------------
def test_role_permissions(client):
    seeker, rec = H(client, "candidate@hirespark.dev"), H(client, "hr@novacore.dev")
    body = {"title": "Test Job", "description": "x" * 40, "location": "Chennai"}
    assert client.post("/jobs", json=body, headers=seeker).status_code == 403
    assert client.get("/admin/stats", headers=rec).status_code == 403
    r = client.post("/jobs", json={**body, "skills": ["Python"]}, headers=rec)
    assert r.status_code == 201 and r.json()["skills"] == ["Python"]
    jid = r.json()["id"]
    # recruiter cannot edit a job that belongs to another company
    other = client.get("/jobs?page_size=50", headers=seeker).json()["items"]
    foreign = next(j for j in other if j["company"]["id"] != r.json()["company"]["id"])
    assert client.put(f"/jobs/{foreign['id']}", json=body, headers=rec).status_code == 403
    assert client.delete(f"/jobs/{jid}", headers=rec).status_code == 204


# ---------------- resume validation ----------------
def test_resume_validation(client):
    h = H(client, "priya@test.dev")
    bad = client.post("/users/me/resume", headers=h, files={"file": ("evil.exe", b"MZ....", "application/octet-stream")})
    assert bad.status_code == 400
    fake = client.post("/users/me/resume", headers=h, files={"file": ("fake.pdf", b"not a pdf", "application/pdf")})
    assert fake.status_code == 400
    big = client.post("/users/me/resume", headers=h, files={"file": ("big.pdf", b"%PDF" + b"0" * (6 * 1024 * 1024), "application/pdf")})
    assert big.status_code == 413


# ---------------- ATS unit ----------------
def test_ats_scoring_is_explainable():
    parsed = {"skills": ["Python", "SQL", "FastAPI", "PostgreSQL"], "years_experience": 2, "education_level": 2}
    res = score_resume(parsed, "Backend", "Need Python SQL FastAPI PostgreSQL Docker Redis", ["Python", "SQL", "FastAPI", "PostgreSQL", "Docker", "Redis"], 2)
    assert res["matching_skills"] == ["FastAPI", "PostgreSQL", "Python", "SQL"]
    assert res["missing_skills"] == ["Docker", "Redis"]
    assert res["skills_match"] == 67 and res["experience_match"] == 100
    assert any("advisory" in e for e in res["explanation"])


# ---------------- full pipeline ----------------
@pytest.fixture(scope="module")
def pipeline(client):
    seeker, rec = H(client, "candidate@hirespark.dev"), H(client, "hr@novacore.dev")
    up = client.post("/users/me/resume", headers=seeker, files={"file": ("resume.docx", make_resume(RESUME_TEXT), DOCX[2])})
    assert up.status_code == 201, up.text
    assert "Python" in up.json()["parsed"]["skills"]
    # the recruiter belongs to company #1 (first sample company); create one of their jobs
    job = client.post("/jobs", headers=rec, json={
        "title": "Python Backend Developer", "location": "Chennai", "role_track": "Python Developer",
        "description": "Build APIs with Python, FastAPI, PostgreSQL, Docker and Redis for our platform team.",
        "skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "Redis", "SQL"], "min_experience_years": 0}).json()
    from .conftest import author_questions
    author_questions(client, rec, job["id"])
    return {"seeker": seeker, "rec": rec, "job": job}


def test_apply_flow_and_privacy(client, pipeline):
    s, rec, job = pipeline["seeker"], pipeline["rec"], pipeline["job"]
    an = client.post("/ats/analyze", headers=s, json={"job_id": job["id"]}).json()
    assert an["eligible"]
    assert {"Python", "FastAPI", "PostgreSQL", "Docker", "Redis"} <= set(an["result"]["matching_skills"])
    assert an["result"]["missing_skills"] == []
    assert an["result"]["overall"] >= 90
    r = client.post("/applications", headers=s, json={"job_id": job["id"]})
    assert r.status_code == 201
    app_id = r.json()["id"]
    assert r.json()["stage"] == "submitted"
    assert client.post("/applications", headers=s, json={"job_id": job["id"]}).status_code == 409  # no duplicates
    # a different candidate cannot see this application
    other = H(client, "karthik@test.dev")
    assert client.get(f"/applications/{app_id}", headers=other).status_code == 404
    assert client.get(f"/ats/results/{app_id}", headers=other).status_code == 404
    # a recruiter from another company cannot either
    reg = client.post("/auth/register", json={"email": "r3@test.dev", "password": "Password@123", "full_name": "Other Rec", "role": "recruiter", "company_name": "Foreign Co"})
    foreign = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert client.get(f"/applications/{app_id}", headers=foreign).status_code == 404
    assert client.patch(f"/applications/{app_id}/status", headers=foreign, json={"stage": "aptitude"}).status_code == 404
    # candidates cannot change status
    assert client.patch(f"/applications/{app_id}/status", headers=s, json={"stage": "selected"}).status_code == 403
    # owning recruiter sees applicants + ATS
    lst = client.get(f"/applications/job/{job['id']}", headers=rec).json()
    assert lst[0]["ats_score"] is not None and lst[0]["candidate"]["full_name"]
    pipeline["app_id"] = app_id


def test_assessments_require_unlock_and_recruiter_decides(client, pipeline):
    s, rec, app_id = pipeline["seeker"], pipeline["rec"], pipeline["app_id"]
    assert client.get("/assessments", headers=s).json() == []
    # recruiter completes resume screening -> unlocks the aptitude round
    assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "resume_screening"}).status_code == 200
    assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "aptitude"}).status_code == 200
    lst = client.get("/assessments", headers=s).json()
    assert lst[0]["kind"] == "aptitude" and lst[0]["ready"] is True
    aid = lst[0]["assessment_id"]

    st = client.post(f"/assessments/{aid}/start", headers=s).json()
    qs = st["questions"]
    assert len(qs) == 4 and all("correct_index" not in q for q in qs)  # exactly the 4 the recruiter wrote
    assert all(q["category"] == "custom" for q in qs)
    # reload resumes the same attempt
    assert client.post(f"/assessments/{aid}/start", headers=s).json()["attempt_id"] == st["attempt_id"]

    # pass mark is 50% of the recruiter's paper (2 of 4): 1 correct => below the mark
    good = correct_answers(qs)
    res = client.post(f"/assessments/{aid}/submit", headers=s, json={"answers": good[:1]}).json()
    assert res["score"] == 1 and res["passed"] is False and res["total_marks"] == 4 and res["pass_mark"] == 2
    assert res["review"][0]["prompt"]
    assert client.post(f"/assessments/{aid}/submit", headers=s, json={"answers": []}).status_code == 409

    # recruiter decides to allow a retake
    assert client.patch(f"/assessments/applications/{app_id}/allow-retake", headers=rec).status_code == 200
    st2 = client.post(f"/assessments/{aid}/start", headers=s).json()
    res2 = client.post(f"/assessments/{aid}/submit", headers=s, json={"answers": correct_answers(st2["questions"])[:2]}).json()
    assert res2["score"] == 2 and res2["passed"] is True and res2["next_stage"] is None
    # passing does NOT move the candidate: only the recruiter ticking them does
    assert client.get(f"/applications/{app_id}", headers=s).json()["stage"] == "aptitude"
    adv = client.post(f"/recruiter/jobs/{pipeline['job']['id']}/advance", headers=rec, json={"from_round": "aptitude", "advance_ids": [app_id]})
    assert adv.status_code == 200 and adv.json()["advanced"][0]["application_id"] == app_id
    assert client.get(f"/applications/{app_id}", headers=s).json()["stage"] == "technical"


def test_technical_assessment_and_proctoring(client, pipeline):
    s, app_id = pipeline["seeker"], pipeline["app_id"]
    lst = client.get("/assessments", headers=s).json()
    t = next(a for a in lst if a["kind"] == "technical")
    st = client.post(f"/assessments/{t['assessment_id']}/start", headers=s).json()
    qs = st["questions"]
    assert sorted(q["qtype"] for q in qs) == ["coding", "program"]  # no multiple choice / fill in the blank
    assert sum(q["marks"] for q in qs) == 15
    assert all("test_cases" not in q for q in qs)

    # proctoring: violations accumulate and force termination at the limit
    aid = st["attempt_id"]
    assert client.post(f"/assessments/attempts/{aid}/violation", headers=s, json={"kind": "bogus"}).status_code == 422
    r = None
    for kind in ("tab_switch", "phone_detected", "copy_paste"):
        r = client.post(f"/assessments/attempts/{aid}/violation", headers=s, json={"kind": kind}).json()
    assert r["should_terminate"] is True
    out = client.post(f"/assessments/attempts/{aid}/terminate", headers=s, json={"answers": []}).json()
    assert out["terminated"] is True and out["passed"] is False and out["total_marks"] == 15 and out["pass_mark"] == 8
    assert client.get(f"/applications/{app_id}", headers=s).json()["stage"] == "technical"  # no auto-reject


def test_coding_judge_and_sql():
    ok = code_runner.run_python("def f(a):\n    return a*2\n", "f", [{"args": [2], "expected": 4}, {"args": [3], "expected": 6}])
    assert ok["passed"] == 2
    bad = code_runner.run_python("def f(a):\n    return a\n", "f", [{"args": [2], "expected": 4}])
    assert bad["passed"] == 0
    assert code_runner.run_python("def f(a):\n    while True: pass\n", "f", [{"args": [1], "expected": 1}])["error"]
    schema = "CREATE TABLE t(a INT); INSERT INTO t VALUES (1),(2);"
    assert code_runner.run_sql("SELECT SUM(a) FROM t", schema, [[3]])["passed"] == 1
    assert code_runner.run_sql("DROP TABLE t", schema, [[3]])["passed"] == 0
    assert code_runner.run_sql("SELECT 1; DROP TABLE t", schema, [[1]])["passed"] == 0


def test_ai_interview_and_human_review_gate(client, pipeline):
    s, rec, app_id = pipeline["seeker"], pipeline["rec"], pipeline["app_id"]
    # not unlocked yet
    assert client.post(f"/interviews/start/{app_id}", headers=s).status_code == 409
    assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "ai_interview", "note": "Passed technical (manual override)"}).status_code == 200
    iv = client.post(f"/interviews/start/{app_id}", headers=s).json()
    assert iv["total_questions"] == 3 and iv["seconds_per_question"] == 120
    while iv.get("current_question"):
        iv = client.post(f"/interviews/{iv['id']}/answer", headers=s, json={
            "answer": "First, I would design the API with FastAPI and PostgreSQL because it is reliable. Then I would add tests, "
                      "validation and Docker. For example, I built a job portal. However there are trade-offs to consider."}).json()
    done = client.post(f"/interviews/{iv['id']}/finish", headers=s).json()
    assert done["report"]["requires_recruiter_review"] is True
    # offer is blocked until a recruiter reviews the AI interview
    assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "offer"}).status_code == 409
    assert client.post(f"/interviews/application/{app_id}/feedback", headers=s, json={"rating": 5}).status_code == 403
    assert client.post(f"/interviews/application/{app_id}/feedback", headers=rec, json={"rating": 4, "comments": "Solid"}).status_code == 201
    assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "offer"}).status_code == 200
    assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "selected"}).status_code == 200
    d = client.get("/applications/dashboard/me", headers=s).json()
    assert d["total"] >= 1 and d["by_stage"]["selected"] == 1
    hist = client.get(f"/applications/{app_id}", headers=s).json()["history"]
    assert [h["stage"] for h in hist][0] == "submitted" and hist[-1]["stage"] == "selected"
    notes = client.get("/notifications", headers=s).json()
    assert any("Application update" in n["title"] for n in notes)


def test_rejection_requires_feedback(client, pipeline):
    s, rec, job = H(client, "karthik@test.dev"), pipeline["rec"], pipeline["job"]
    client.post("/users/me/resume", headers=s, files={"file": ("r.docx", make_resume(RESUME_TEXT), DOCX[2])})
    app_id = client.post("/applications", headers=s, json={"job_id": job["id"]}).json()["id"]
    assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "rejected"}).status_code == 422
    assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "rejected", "note": "Requirements not met"}).status_code == 200


# ---------------- social / messaging / admin ----------------
def test_social_and_messaging(client):
    a, b = H(client, "priya@test.dev"), H(client, "karthik@test.dev")
    uid_b = client.get("/users/me", headers=b).json()["id"]
    uid_a = client.get("/users/me", headers=a).json()["id"]
    post = client.post("/posts", headers=a, json={"content": "Hello network", "link_url": "https://example.com"}).json()
    assert client.post("/posts", headers=a, json={"content": "x", "link_url": "javascript:alert(1)"}).status_code == 422
    assert client.post(f"/posts/{post['id']}/like", headers=b).json()["likes"] == 1
    assert client.post(f"/posts/{post['id']}/comments", headers=b, json={"content": "Nice!"}).status_code == 201
    assert client.post(f"/posts/{post['id']}/repost", headers=b).status_code == 201
    assert client.delete(f"/posts/{post['id']}", headers=b).status_code == 403
    # messaging needs an accepted connection
    assert client.post("/messages", headers=a, json={"recipient_id": uid_b, "body": "hi"}).status_code == 403
    assert client.post(f"/connections/{uid_b}", headers=a).status_code == 201
    assert client.patch(f"/connections/{uid_a}?accept=true", headers=b).json()["status"] == "accepted"
    assert client.post("/messages", headers=a, json={"recipient_id": uid_b, "body": "hi"}).status_code == 201
    assert client.get(f"/messages?with_user={uid_a}", headers=b).json()[0]["body"] == "hi"
    assert client.get("/messages", headers=a).json()[0]["user_id"] == uid_b


def test_websocket_realtime(client):
    a, b = H(client, "priya@test.dev"), H(client, "karthik@test.dev")
    uid_b = client.get("/users/me", headers=b).json()["id"]
    tok_a, tok_b = a["Authorization"].split()[1], b["Authorization"].split()[1]
    with client.websocket_connect(f"/ws/chat?token={tok_b}") as wb, client.websocket_connect(f"/ws/chat?token={tok_a}") as wa:
        wa.send_json({"recipient_id": uid_b, "body": "ping over websocket"})
        assert wb.receive_json()["body"] == "ping over websocket"
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/chat?token=bad"):
            pass


def test_admin_controls(client):
    adm = H(client, "root@test.dev")
    s = H(client, "candidate@hirespark.dev")
    assert client.get("/admin/stats", headers=adm).json()["jobs"] >= 25
    jobs = client.get("/jobs?page_size=1", headers=s).json()["items"]
    jid = jobs[0]["id"]
    assert client.patch(f"/admin/jobs/{jid}/flag", headers=adm).status_code == 200
    assert client.get(f"/jobs/{jid}", headers=s).status_code == 404  # fraudulent listing hidden
    assert client.post("/reports", headers=s, json={"target_type": "job", "target_id": jid, "reason": "Looks fraudulent"}).status_code == 201
    assert len(client.get("/admin/reports", headers=adm).json()) >= 1
    assert client.patch("/admin/companies/1/verify", headers=adm).json()["is_verified"] is True


def test_recruiter_analytics(client):
    rec = H(client, "hr@novacore.dev")
    an = client.get("/recruiter/analytics", headers=rec).json()
    assert an["applications"] >= 1 and an["avg_ats_score"] is not None


def test_aptitude_generators_are_correct():
    rng = random.Random(1)
    for gen in QUANT + LOGICAL_GEN:
        for _ in range(200):
            prompt, opts, idx, _ = gen(rng)
            assert len(opts) == 4 and len(set(opts)) == 4, (gen.__name__, prompt, opts)
            assert 0 <= idx < 4
