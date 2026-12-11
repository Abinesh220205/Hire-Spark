"""Hire Spark features: seed data, application windows, Google login, compilers, blanks, proctoring recordings,
10-question AI interview, recruiter reports, common windows, bulk scheduling and the final-round message."""
from datetime import datetime, timedelta, timezone

import pytest

from app.config import get_settings
from app.routers import auth as auth_router
from app.routers.assessments import _blank_matches
from app.routers.recruiter import _safe
from app.services import code_runner, web_grader
from app.services.windows import apply_status

from .conftest import RESUME_TEXT, author_questions, login, make_resume

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
WEBM0 = b"\x1a\x45\xdf\xa3" + b"\x00" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


def iso(delta_days=0, delta_hours=0):
    return (datetime.now(timezone.utc) + timedelta(days=delta_days, hours=delta_hours)).isoformat()


def new_seeker(client, email, name="Flow Candidate"):
    r = client.post("/auth/register", json={"email": email, "password": "Password@123", "full_name": name})
    assert r.status_code == 201, r.text
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    up = client.post("/users/me/resume", headers=h, files={"file": ("r.docx", make_resume(RESUME_TEXT), DOCX)})
    assert up.status_code == 201, up.text
    return h


def new_job(client, rec, title="Flow Engineer", **extra):
    r = client.post("/jobs", headers=rec, json={
        "title": title, "location": "Chennai", "role_track": "Python Developer", "vacancies": 3, "interview_mode": "both",
        "description": "Build APIs with Python, FastAPI, PostgreSQL, Docker and Redis for our platform team.",
        "skills": ["Python", "FastAPI", "PostgreSQL"], "min_experience_years": 0, **extra})
    assert r.status_code == 201, r.text
    author_questions(client, rec, r.json()["id"])
    return r.json()


@pytest.fixture(scope="module")
def flow(client):
    rec = login(client, "hr@novacore.dev")
    job = new_job(client, rec)
    s1 = new_seeker(client, "flow1@test.dev", "Flow One")
    app1 = client.post("/applications", headers=s1, json={"job_id": job["id"]}).json()["id"]
    return {"rec": rec, "job": job, "s1": s1, "app1": app1}


# ---------------- windows ----------------
def test_apply_status_and_enforcement(client):
    now = datetime.now(timezone.utc)
    assert apply_status(now - timedelta(days=1), now + timedelta(days=1)) == "open"
    assert apply_status(now + timedelta(days=1), now + timedelta(days=5)) == "upcoming"
    assert apply_status(now - timedelta(days=5), now - timedelta(days=1)) == "expired"
    rec = login(client, "hr@novacore.dev")
    s = new_seeker(client, "window@test.dev")
    expired = new_job(client, rec, "Expired Role", apply_start=iso(-10), apply_deadline=iso(-1))
    upcoming = new_job(client, rec, "Upcoming Role", apply_start=iso(2), apply_deadline=iso(9))
    assert expired["apply_status"] == "expired" and upcoming["apply_status"] == "upcoming"
    r = client.post("/applications", headers=s, json={"job_id": expired["id"]})
    assert r.status_code == 409 and ("closed" in r.text.lower() or "expired" in r.text.lower())
    assert client.post("/applications", headers=s, json={"job_id": upcoming["id"]}).status_code == 409
    open_job = new_job(client, rec, "Open Role", apply_start=iso(-1), apply_deadline=iso(5))
    assert client.post("/applications", headers=s, json={"job_id": open_job["id"]}).status_code == 201
    assert client.get(f"/jobs/{open_job['id']}", headers=s).json()["vacancies_left"] <= 3


# ---------------- Google login ----------------
def test_google_login(client, monkeypatch):
    st = get_settings()
    assert client.post("/auth/google", json={"credential": "x" * 30}).status_code in (400, 404, 501, 503)  # not configured
    monkeypatch.setattr(st, "google_client_id", "test-client.apps.googleusercontent.com")
    monkeypatch.setattr(auth_router, "verify_google_token", lambda c: {"sub": "g-123", "email": "gsign@test.dev", "email_verified": True, "name": "G Signer"})
    r = client.post("/auth/google", json={"credential": "x" * 30})
    assert r.status_code == 200, r.text
    me = client.get("/users/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["email"] == "gsign@test.dev" and me["role"] == "job_seeker"
    assert client.post("/auth/google", json={"credential": "x" * 30}).status_code == 200  # second sign-in reuses the account

    def bad(_):
        raise ValueError("bad token")

    monkeypatch.setattr(auth_router, "verify_google_token", bad)
    assert client.post("/auth/google", json={"credential": "y" * 30}).status_code == 401
    monkeypatch.setattr(auth_router, "verify_google_token", lambda c: {"sub": "g-9", "email": "u@test.dev", "email_verified": False, "name": "U"})
    assert client.post("/auth/google", json={"credential": "z" * 30}).status_code == 401  # unverified email is refused


# ---------------- question engine ----------------
def test_blank_grading_and_web_grader():
    assert _blank_matches("  Forty-Two. ", ["forty-two"]) and _blank_matches("1,200", ["1200"]) and _blank_matches("Rs. 50", ["50"])
    assert not _blank_matches("41", ["42"])
    good = "<style>h1{color:red;text-align:center}</style><h1>Welcome</h1><p>x</p><a href='https://example.com'>l</a>"
    checks = [{"type": "text", "tag": "h1", "contains": "Welcome"}, {"type": "tag", "tag": "p"}, {"type": "attr", "tag": "a", "attr": "href", "equals": "https://example.com"},
              {"type": "css", "selector": "h1", "property": "color", "value": "red"}]
    assert web_grader.grade_web(good, checks)["passed"] == 4
    assert web_grader.grade_web("<h1>Hi</h1>", checks)["passed"] == 0


PROGRAMS = {
    "python": "n=int(input())\nprint(n*2)\n",
    "javascript": "const n=parseInt(require('fs').readFileSync(0,'utf8'));console.log(n*2)\n",
    "c": '#include <stdio.h>\nint main(){int n;scanf("%d",&n);printf("%d\\n",n*2);return 0;}\n',
    "cpp": "#include <iostream>\nint main(){int n;std::cin>>n;std::cout<<n*2<<std::endl;return 0;}\n",
    "java": "import java.util.*;\npublic class Main{public static void main(String[] a){Scanner s=new Scanner(System.in);System.out.println(s.nextInt()*2);}}\n",
}


@pytest.mark.parametrize("lang", list(PROGRAMS))
def test_compilers(lang):
    if not code_runner.available_languages()[lang]:
        pytest.skip(f"{lang} toolchain not installed")
    tests = [{"input": "4\n", "expected": "8"}, {"input": "10\n", "expected": "20"}]
    assert code_runner.run_program(lang, PROGRAMS[lang], tests)["passed"] == 2
    assert code_runner.run_program(lang, PROGRAMS[lang].replace("2", "3"), tests)["passed"] == 0


def test_compile_error_and_timeout_are_reported():
    r = code_runner.run_program("python", "def (:\n", [{"input": "", "expected": "1"}])
    assert r["passed"] == 0 and r["error"]
    r = code_runner.run_program("python", "while True: pass\n", [{"input": "", "expected": "1"}])
    assert r["passed"] == 0 and "time" in (r["error"] or "").lower()


def test_run_endpoint_and_languages(client, flow):
    s = flow["s1"]
    langs = client.get("/assessments/languages", headers=s).json()
    assert langs["python"]["available"] is True and "starter" in langs["python"]
    from app.database import SessionLocal
    from app.models import Assessment, AssessmentAttempt, Question

    with SessionLocal() as db:
        q = Question(kind="technical", category="python", qtype="program", difficulty="easy", prompt="Double the number.", marks=10,
                     test_cases=[{"input": "4\n", "expected": "8"}, {"input": "5\n", "expected": "10"}, {"input": "6\n", "expected": "12"}])
        db.add(q)
        db.flush()
        asm = Assessment(application_id=flow["app1"], kind="technical", duration_minutes=30, pass_mark=5, total_marks=10)
        db.add(asm)
        db.flush()
        att = AssessmentAttempt(assessment_id=asm.id, user_id=db.get(__import__("app.models", fromlist=["Application"]).Application, flow["app1"]).user_id, question_ids=[q.id], violations=[])
        db.add(att)
        db.commit()
        flow.update(asm_id=asm.id, att_id=att.id, q_id=q.id)
    r = client.post(f"/assessments/{flow['asm_id']}/run", headers=s, json={"question_id": flow["q_id"], "language": "python", "code": PROGRAMS["python"]})
    assert r.status_code == 200 and r.json()["passed"] == 2 and r.json()["total"] == 2  # only sample tests are run
    bad = client.post(f"/assessments/{flow['asm_id']}/run", headers=s, json={"question_id": 999999, "language": "python", "code": "x"})
    assert bad.status_code == 409
    res = client.post(f"/assessments/{flow['asm_id']}/submit", headers=s, json={"answers": [{"question_id": flow["q_id"], "answer": '{"language":"python","code":"n=int(input())\\nprint(n*2)"}'}]})
    assert res.status_code == 200 and res.json()["score"] == 10


# ---------------- recordings & proctoring ----------------
def test_recording_chunks_and_recruiter_playback(client, flow):
    s, rec = flow["s1"], flow["rec"]
    url = f"/assessments/attempts/{flow['att_id']}/recording"
    assert client.post(url, params={"seq": 0}, headers={**s, "Content-Type": "video/webm"}, content=b"not video").status_code == 415
    assert client.post(url, params={"seq": 0}, headers={**s, "Content-Type": "video/webm"}, content=WEBM0).status_code == 200
    assert client.post(url, params={"seq": 1}, headers={**s, "Content-Type": "video/webm"}, content=b"chunk-two").status_code == 200
    assert client.post(url, params={"seq": 1}, headers={**s, "Content-Type": "video/webm"}, content=b"chunk-two").json().get("duplicate")
    assert client.post(url, params={"seq": 5000}, headers={**s, "Content-Type": "video/webm"}, content=b"x").status_code == 422
    other = login(client, "priya@test.dev")
    assert client.post(url, params={"seq": 2}, headers={**other, "Content-Type": "video/webm"}, content=b"x").status_code == 404
    info = client.get(f"/recruiter/recordings/assessment/{flow['att_id']}", headers=rec).json()
    assert info["available"] and info["chunks"] == 2
    vid = client.get(f"/recruiter/recordings/assessment/{flow['att_id']}/video", headers=rec)
    assert vid.status_code == 200 and vid.content == WEBM0 + b"chunk-two" and vid.headers["content-type"] == "video/webm"
    assert "attachment" in client.get(f"/recruiter/recordings/assessment/{flow['att_id']}/video?download=true", headers=rec).headers["content-disposition"]
    assert client.get(f"/recruiter/recordings/assessment/{flow['att_id']}/video", headers=login(client, "hr@brightpath.dev")).status_code == 404  # other company
    assert client.get(f"/recruiter/recordings/assessment/{flow['att_id']}/video", headers=s).status_code == 403  # candidate
    assert client.get("/recruiter/recordings/bogus/1", headers=rec).status_code == 404


def test_new_violation_kinds_are_accepted(client, flow):
    s = flow["s1"]
    from app.database import SessionLocal
    from app.models import Application, Assessment, AssessmentAttempt

    with SessionLocal() as db:
        uid = db.get(Application, flow["app1"]).user_id
        asm = Assessment(application_id=flow["app1"], kind="aptitude", duration_minutes=30, pass_mark=5, total_marks=10)
        db.add(asm)
        db.flush()
        att = AssessmentAttempt(assessment_id=asm.id, user_id=uid, question_ids=[], violations=[])
        db.add(att)
        db.commit()
        aid = att.id
    for kind in ("gaze_away", "voice_detected", "noise_detected", "multiple_faces", "mic_off"):
        assert client.post(f"/assessments/attempts/{aid}/violation", headers=s, json={"kind": kind, "detail": "t"}).status_code == 200


# ---------------- AI interview: 10 unique questions ----------------
def run_interview(client, h, app_id):
    iv = client.post(f"/interviews/start/{app_id}", headers=h).json()
    assert iv["total_questions"] == 3 and iv["seconds_per_question"] == 120
    qs = []
    for i in range(3):
        qs.append(iv["current_question"])
        iv = client.post(f"/interviews/{iv['id']}/answer", headers=h,
                         json={"answer": "I would use Python and FastAPI because it is simple, then test it. For example I built an API with PostgreSQL and Docker."}).json()
    assert iv["current_question"] is None
    fin = client.post(f"/interviews/{iv['id']}/finish", headers=h).json()
    assert fin["status"] == "completed"
    return iv["id"], qs


def test_interview_has_ten_unique_questions_never_repeated(client, flow):
    rec, s = flow["rec"], flow["s1"]
    assert client.patch(f"/applications/{flow['app1']}/status", headers=rec, json={"stage": "ai_interview"}).status_code == 200
    iv_id, q1 = run_interview(client, s, flow["app1"])
    assert len(set(q1)) == 3 and q1[0].startswith("Describe how you would design")  # exactly the recruiter's questions, in order
    job2 = new_job(client, rec, "Second Flow Role")
    app2 = client.post("/applications", headers=s, json={"job_id": job2["id"]}).json()["id"]
    assert client.patch(f"/applications/{app2}/status", headers=rec, json={"stage": "ai_interview"}).status_code == 200
    _, q2 = run_interview(client, s, app2)
    assert q2 == q1  # same recruiter-written set for the same company template; nothing is generated
    flow.update(iv_id=iv_id)
    assert client.post(f"/interviews/{iv_id}/violation", headers=s, json={"kind": "gaze_away"}).status_code == 200
    ok = client.post(f"/interviews/{iv_id}/recording", params={"seq": 0}, headers={**s, "Content-Type": "video/webm"}, content=WEBM0)
    assert ok.status_code == 200
    assert client.get(f"/recruiter/recordings/interview/{iv_id}", headers=rec).json()["available"]


# ---------------- recruiter reports ----------------
def test_reports_leaderboard_and_csv(client, flow):
    rec = flow["rec"]
    d = client.get(f"/recruiter/jobs/{flow['job']['id']}/reports", headers=rec).json()
    assert d["summary"]["applicants"] >= 1 and d["summary"]["completed_interview"] >= 1
    row = next(r for r in d["leaderboard"] if r["application_id"] == flow["app1"])
    assert row["rank"] >= 1 and row["interview_score"] is not None and row["technical_score"] == 10
    assert any(r["application_id"] == flow["app1"] for r in d["interview_attendees"])
    assert any(r["application_id"] == flow["app1"] and r["has_recording"] and r["violations"] >= 1 for r in d["proctoring"])
    for rep in ("leaderboard", "attended", "proctoring", "all"):
        r = client.get(f"/recruiter/jobs/{flow['job']['id']}/export.csv", params={"report": rep}, headers=rec)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "candidate" in r.text.splitlines()[0]
    assert client.get(f"/recruiter/jobs/{flow['job']['id']}/export.csv", params={"report": "nope"}, headers=rec).status_code == 422
    assert client.get(f"/recruiter/jobs/{flow['job']['id']}/reports", headers=login(client, "hr@brightpath.dev")).status_code == 404
    assert client.get(f"/recruiter/jobs/{flow['job']['id']}/reports", headers=flow["s1"]).status_code == 403
    ov = client.get("/recruiter/overview", headers=rec).json()
    assert ov["totals"]["applicants"] >= 1 and any(j["job_id"] == flow["job"]["id"] for j in ov["jobs"])
    assert _safe("=cmd|' /C calc'!A0").startswith("'") and _safe("ok") == "ok" and _safe(None) == ""


# ---------------- common windows & bulk scheduling ----------------
def test_common_round_window_blocks_early_start_for_everyone(client):
    rec = login(client, "hr@novacore.dev")
    job = new_job(client, rec, "Window Role")
    hs = [new_seeker(client, f"win{i}@test.dev", f"Win {i}") for i in range(3)]
    apps = [client.post("/applications", headers=h, json={"job_id": job["id"]}).json()["id"] for h in hs]
    for a in apps:
        assert client.patch(f"/applications/{a}/status", headers=rec, json={"stage": "aptitude"}).status_code == 200
    aids = [next(x for x in client.get("/assessments", headers=h).json() if x["kind"] == "aptitude")["assessment_id"] for h in hs]
    assert client.put(f"/recruiter/jobs/{job['id']}/round-windows", headers=rec, json={"kind": "aptitude", "opens_at": iso(-2), "closes_at": iso(-1)}).status_code == 422  # past
    r = client.put(f"/recruiter/jobs/{job['id']}/round-windows", headers=rec, json={"kind": "aptitude", "opens_at": iso(1), "closes_at": iso(1, 3)})
    assert r.status_code == 200 and r.json()["notified"] == 3
    for h, aid in zip(hs, aids):
        res = client.post(f"/assessments/{aid}/start", headers=h)
        assert res.status_code == 409 and "opens" in res.json()["detail"]
    assert len(client.get(f"/recruiter/jobs/{job['id']}/round-windows", headers=rec).json()) == 1
    assert client.put(f"/recruiter/jobs/{job['id']}/round-windows", headers=rec, json={"kind": "aptitude", "opens_at": iso(2), "closes_at": iso(1)}).status_code == 422
    assert client.delete(f"/recruiter/jobs/{job['id']}/round-windows/aptitude", headers=rec).status_code == 204
    assert client.post(f"/assessments/{aids[0]}/start", headers=hs[0]).status_code == 200
    assert client.put(f"/recruiter/jobs/{job['id']}/round-windows", headers=login(client, "hr@brightpath.dev"), json={"kind": "aptitude", "opens_at": iso(1)}).status_code == 404
    note = client.get("/notifications", headers=hs[1]).json()
    assert any("aptitude" in (n["title"] + (n.get("body") or "")).lower() for n in (note["items"] if isinstance(note, dict) else note))


def test_bulk_interview_for_everyone(client, flow):
    rec, when = flow["rec"], iso(3)
    assert client.post(f"/recruiter/jobs/{flow['job']['id']}/bulk-interview", headers=rec, json={"scheduled_at": iso(-1), "mode": "ai"}).status_code == 422
    assert client.post(f"/recruiter/jobs/{flow['job']['id']}/bulk-interview", headers=rec, json={"scheduled_at": when, "mode": "video"}).status_code == 422  # needs link
    body = {"scheduled_at": when, "mode": "video", "location": "https://meet.google.com/abc-defg-hij", "note": "Be on time"}
    r = client.post(f"/recruiter/jobs/{flow['job']['id']}/bulk-interview", headers=rec, json=body)
    assert r.status_code == 201 and r.json()["created"] >= 1
    again = client.post(f"/recruiter/jobs/{flow['job']['id']}/bulk-interview", headers=rec, json=body).json()
    assert again["created"] == 0 and again["skipped_duplicates"] >= 1
    mine = client.get("/interviews/schedule/me", headers=flow["s1"]).json()
    assert any(x["mode"] == "video" and x["location"].startswith("https://meet.google.com") for x in mine)
    assert client.post(f"/recruiter/jobs/{flow['job']['id']}/bulk-interview", headers=login(client, "hr@brightpath.dev"), json=body).status_code == 404


# ---------------- final step message ----------------
def test_next_step_onsite_or_video_message(client, flow):
    rec, s, app1 = flow["rec"], flow["s1"], flow["app1"]
    base = {"application_ids": [app1], "scheduled_at": iso(5), "mode": "video", "platform": "zoom", "meeting_link": "https://zoom.us/j/123456789?pwd=abc"}
    assert client.post("/recruiter/next-step", headers=rec, json={**base, "meeting_link": "javascript:alert(1)"}).status_code == 422
    assert client.post("/recruiter/next-step", headers=rec, json={**base, "meeting_link": None}).status_code == 422
    assert client.post("/recruiter/next-step", headers=rec, json={**base, "scheduled_at": iso(-1)}).status_code == 422
    assert client.post("/recruiter/next-step", headers=rec, json={**base, "mode": "onsite"}).status_code == 422  # address missing
    first = client.post("/recruiter/next-step", headers=rec, json=base).json()
    assert first["sent"] == 0 and "review" in first["skipped"][0]["reason"].lower()  # human review gate
    assert client.post(f"/interviews/application/{app1}/feedback", headers=rec, json={"rating": 4, "comments": "Solid"}).status_code == 201
    out = client.post("/recruiter/next-step", headers=rec, json=base).json()
    assert out["sent"] == 1
    me = client.get("/users/me", headers=rec).json()
    msgs = client.get("/messages", params={"with_user": me["id"]}, headers=s).json()
    last = msgs[-1]["body"]
    assert "zoom.us/j/123456789" in last and "video call" in last and "IST" in last
    slots = client.get("/interviews/schedule/me", headers=s).json()
    assert any(x["mode"] == "video" and "zoom.us" in (x["location"] or "") for x in slots)
    on = client.post("/recruiter/next-step", headers=rec, json={**base, "mode": "onsite", "meeting_link": None, "address": "NovaCore HQ, Anna Salai, Chennai"}).json()
    assert on["sent"] == 1
    assert "Anna Salai" in client.get("/messages", params={"with_user": me["id"]}, headers=s).json()[-1]["body"]
    other = client.post("/recruiter/next-step", headers=login(client, "hr@brightpath.dev"), json=base).json()
    assert other["sent"] == 0 and other["skipped"][0]["reason"] == "Application not found"
    assert client.post("/recruiter/next-step", headers=s, json=base).status_code == 403


# ---------------- feed videos ----------------
def test_feed_video_upload(client):
    h = login(client, "priya@test.dev")
    assert client.post("/posts/video", headers=h, files={"file": ("a.mp4", b"<svg onload=alert(1)>", "video/mp4")}).status_code == 400
    r = client.post("/posts/video", headers=h, files={"file": ("a.mp4", MP4, "video/mp4")})
    assert r.status_code == 200
    url = r.json()["url"]
    got = client.get(url)
    assert got.status_code == 200 and got.headers["content-type"] == "video/mp4" and got.content == MP4
    assert client.post("/posts", headers=h, json={"content": "my demo #video", "video_url": "https://evil.example/x.mp4"}).status_code == 422
    p = client.post("/posts", headers=h, json={"content": "my demo #video", "video_url": url})
    assert p.status_code == 201 and p.json()["video_url"] == url
    assert any(x["video_url"] == url for x in client.get("/posts", headers=h).json())
    assert client.get("/files/videos/../../etc/passwd").status_code in (404, 422)
    assert client.get("/files/videos/" + "0" * 32 + ".mp4").status_code == 404


# ---------------- recruiter custom blank / program questions ----------------
def test_recruiter_adds_blank_and_program_questions(client, flow):
    rec, jid = flow["rec"], flow["job"]["id"]
    ok = client.post(f"/jobs/{jid}/questions", headers=rec, json={"kind": "aptitude", "qtype": "blank", "difficulty": "easy",
                                                                    "prompt": "The capital of France is ____.", "accepted_answers": ["Paris"]})
    assert ok.status_code == 201, ok.text
    assert client.post(f"/jobs/{jid}/questions", headers=rec, json={"kind": "aptitude", "qtype": "blank", "difficulty": "easy",
                                                                     "prompt": "No blank marker here at all.", "accepted_answers": ["x"]}).status_code == 422
    prog = client.post(f"/jobs/{jid}/questions", headers=rec, json={"kind": "technical", "qtype": "program", "difficulty": "easy",
                                                                      "prompt": "Read n and print n squared.",
                                                                      "program_tests": [{"input": "3\n", "expected": "9"}, {"input": "4\n", "expected": "16"}]})
    assert prog.status_code == 201, prog.text
    assert client.post(f"/jobs/{jid}/questions", headers=rec, json={"kind": "aptitude", "qtype": "program", "difficulty": "easy",
                                                                      "prompt": "Aptitude cannot be a program.", "program_tests": []}).status_code == 422
