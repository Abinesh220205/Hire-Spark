"""Round board (tick to advance, polite decline, congratulation), manual-only questions, 2-minute interview clock,
course videos + exercises, career guides, video ads, resume watermark payment and the profile Featured/Services/Activity."""
from datetime import datetime, timedelta, timezone

from app.database import SessionLocal
from app.models import Interview

from .conftest import RESUME_TEXT, author_questions, login, make_resume
from .test_hire_spark import MP4, WEBM0, iso, new_job, new_seeker

ADMIN, PRIYA, NOVA = "admin@hirespark.dev", "priya@test.dev", "hr@novacore.dev"


def _msgs(client, h, other_id):
    return client.get("/messages", params={"with_user": other_id}, headers=h).json()


def test_no_questions_no_round(client):
    rec = login(client, NOVA)
    r = client.post("/jobs", headers=rec, json={"title": "Empty Paper Role", "location": "Chennai", "role_track": "Python Developer",
                                                "description": "Build APIs with Python and SQL for our platform team.", "skills": ["Python"]})
    job = r.json()
    s = new_seeker(client, "nopaper@test.dev", "No Paper")
    app_id = client.post("/applications", headers=s, json={"job_id": job["id"]}).json()["id"]
    board = client.get(f"/recruiter/jobs/{job['id']}/rounds", headers=rec).json()
    assert board["questions"] == {"aptitude": 0, "technical": 0, "ai_interview": 0}
    assert [x["key"] for x in board["rounds"]] == ["resume", "aptitude", "technical", "ai_interview"]
    # the recruiter cannot open a round that has no questions of their own
    blocked = client.post(f"/recruiter/jobs/{job['id']}/advance", headers=rec, json={"from_round": "resume", "advance_ids": [app_id]})
    assert blocked.status_code == 409 and "Add your own" in blocked.json()["detail"]
    # even by the old manual status route the candidate cannot start a paper that does not exist
    client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "aptitude"})
    a = client.get("/assessments", headers=s).json()[0]
    assert a["ready"] is False
    assert client.post(f"/assessments/{a['assessment_id']}/start", headers=s).status_code == 409
    client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "ai_interview"})
    assert client.post(f"/interviews/start/{app_id}", headers=s).status_code == 409


def test_tick_to_advance_and_polite_decline_and_congratulation(client):
    rec = login(client, NOVA)
    job = new_job(client, rec, "Tick Role")
    seekers = [new_seeker(client, f"tick{i}@test.dev", f"Tick {i}") for i in range(3)]
    ids = [client.post("/applications", headers=h, json={"job_id": job["id"]}).json()["id"] for h in seekers]
    jid = job["id"]
    board = client.get(f"/recruiter/jobs/{jid}/rounds", headers=rec).json()
    assert {c["application_id"] for c in board["rounds"][0]["candidates"]} >= set(ids)
    assert client.get(f"/recruiter/jobs/{jid}/rounds", headers=seekers[0]).status_code == 403
    assert client.get(f"/recruiter/jobs/{jid}/rounds", headers=login(client, "hr@brightpath.dev")).status_code == 404

    # validation
    assert client.post(f"/recruiter/jobs/{jid}/advance", headers=rec, json={"from_round": "resume"}).status_code == 422
    assert client.post(f"/recruiter/jobs/{jid}/advance", headers=rec, json={"from_round": "resume", "advance_ids": [ids[0]], "decline_ids": [ids[0]]}).status_code == 422
    assert client.post(f"/recruiter/jobs/{jid}/advance", headers=rec, json={"from_round": "resume", "advance_ids": [ids[0]], "schedule_at": iso(-1)}).status_code == 422

    # resume round: tick 0 and 1 (scheduled), leave 2 unticked -> politely declined
    r = client.post(f"/recruiter/jobs/{jid}/advance", headers=rec, json={
        "from_round": "resume", "advance_ids": ids[:2], "decline_ids": [ids[2]], "schedule_at": iso(2), "decline_note": "Keep building projects."}).json()
    assert len(r["advanced"]) == 2 and len(r["declined"]) == 1 and r["to"] == "aptitude"
    assert client.get(f"/applications/{ids[0]}", headers=seekers[0]).json()["stage"] == "aptitude"
    rej = client.get(f"/applications/{ids[2]}", headers=seekers[2]).json()
    assert rej["stage"] == "rejected" and "Thank you for your time" in rej["recruiter_feedback"] and "Keep building projects." in rej["recruiter_feedback"]
    mail = client.get("/notifications", headers=seekers[0]).json()
    assert any("aptitude" in n["title"].lower() for n in (mail["items"] if isinstance(mail, dict) else mail))
    # an application that is no longer in the round is skipped, not changed
    again = client.post(f"/recruiter/jobs/{jid}/advance", headers=rec, json={"from_round": "resume", "advance_ids": [ids[2]]}).json()
    assert again["advanced"] == [] and again["skipped"][0]["reason"] == "No longer in this round"
    # a deadline was set on the assessment
    assert client.get("/assessments", headers=seekers[0]).json()[0]["due_at"]

    # candidate finishes the aptitude test; the score alone changes nothing
    a = client.get("/assessments", headers=seekers[0]).json()[0]
    st = client.post(f"/assessments/{a['assessment_id']}/start", headers=seekers[0]).json()
    client.post(f"/assessments/{a['assessment_id']}/submit", headers=seekers[0], json={"answers": []})
    assert client.get(f"/applications/{ids[0]}", headers=seekers[0]).json()["stage"] == "aptitude"
    # advance 0 to technical, then straight to the AI interview (stage forced through the ticks)
    assert client.post(f"/recruiter/jobs/{jid}/advance", headers=rec, json={"from_round": "aptitude", "advance_ids": [ids[0]], "decline_ids": [ids[1]]}).status_code == 200
    assert client.get(f"/applications/{ids[1]}", headers=seekers[1]).json()["stage"] == "rejected"
    assert client.post(f"/recruiter/jobs/{jid}/advance", headers=rec, json={"from_round": "technical", "advance_ids": [ids[0]], "schedule_at": iso(3)}).status_code == 200
    assert client.get(f"/applications/{ids[0]}", headers=seekers[0]).json()["stage"] == "ai_interview"

    # AI interview: only the recruiter's 3 questions; 2 minutes each
    iv = client.post(f"/interviews/start/{ids[0]}", headers=seekers[0]).json()
    assert iv["total_questions"] == 3 and iv["seconds_per_question"] == 120 and 100 <= iv["seconds_left"] <= 120
    first = iv["current_question"]
    ok = client.post(f"/interviews/{iv['id']}/answer", headers=seekers[0], json={"answer": "I would use Python and FastAPI, then test it carefully."}).json()
    assert ok["scores"]["technical"] >= 0 and ok["current_question"] != first and ok["seconds_left"] > 100
    # simulate the candidate walking away for 3 minutes: the answer is recorded as timed out
    with SessionLocal() as db:
        row = db.get(Interview, iv["id"])
        row.question_started_at = datetime.now(timezone.utc) - timedelta(minutes=3)
        db.commit()
    late = client.post(f"/interviews/{iv['id']}/answer", headers=seekers[0], json={"answer": "too late but long enough answer"}).json()
    assert late["transcript"][-1]["timed_out"] is True and late["transcript"][-1]["a"] == "" and late["scores"]["technical"] == 0
    # an empty answer (client auto-submit at 0:00) is accepted and scored zero
    blank = client.post(f"/interviews/{iv['id']}/answer", headers=seekers[0], json={"answer": ""}).json()
    assert blank["transcript"][-1]["scores"]["technical"] == 0 and blank["current_question"] is None
    assert client.post(f"/interviews/{iv['id']}/finish", headers=seekers[0]).status_code == 200

    # select: blocked until the recruiter has reviewed the interview, then the company congratulates in chat
    sel = client.post(f"/recruiter/jobs/{jid}/advance", headers=rec, json={"from_round": "ai_interview", "advance_ids": [ids[0]]}).json()
    assert sel["advanced"] == [] and "review" in sel["skipped"][0]["reason"].lower()
    assert client.post(f"/interviews/application/{ids[0]}/feedback", headers=rec, json={"rating": 4, "comments": "Good"}).status_code == 201
    sel = client.post(f"/recruiter/jobs/{jid}/advance", headers=rec, json={"from_round": "ai_interview", "advance_ids": [ids[0]]}).json()
    assert sel["to"] == "selected" and len(sel["advanced"]) == 1
    assert client.get(f"/applications/{ids[0]}", headers=seekers[0]).json()["stage"] == "selected"
    rid = client.get("/users/me", headers=rec).json()["id"]
    last = _msgs(client, seekers[0], rid)[-1]["body"]
    assert "Congratulations" in last and "selected" in last and "Tick Role" in last


def test_congratulation_also_on_manual_selection(client):
    rec = login(client, NOVA)
    job = new_job(client, rec, "Manual Select Role")
    s = new_seeker(client, "manualsel@test.dev", "Manual Sel")
    app_id = client.post("/applications", headers=s, json={"job_id": job["id"]}).json()["id"]
    client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "ai_interview"})
    iv = client.post(f"/interviews/start/{app_id}", headers=s).json()
    while iv.get("current_question"):
        iv = client.post(f"/interviews/{iv['id']}/answer", headers=s, json={"answer": "A thorough Python answer, with tests and trade-offs."}).json()
    client.post(f"/interviews/{iv['id']}/finish", headers=s)
    client.post(f"/interviews/application/{app_id}/feedback", headers=rec, json={"rating": 5})
    assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "selected"}).status_code == 200
    rid = client.get("/users/me", headers=rec).json()["id"]
    assert "Congratulations" in _msgs(client, s, rid)[-1]["body"]


def test_interview_question_crud(client):
    rec = login(client, NOVA)
    job = new_job(client, rec, "IQ Role")
    url = f"/recruiter/jobs/{job['id']}/interview-questions"
    got = client.get(url, headers=rec).json()
    assert got["seconds_per_question"] == 120 and len(got["questions"]) == 3
    assert client.post(url, headers=rec, json={"prompt": "short"}).status_code == 422
    q = client.post(url, headers=rec, json={"prompt": "How do you handle database migrations safely?"}).json()
    assert q["seconds"] == 120
    assert client.put(f"/recruiter/interview-questions/{q['id']}", headers=rec, json={"prompt": "How do you roll back a bad migration?"}).json()["prompt"].startswith("How do you roll")
    other = login(client, "hr@brightpath.dev")
    assert client.put(f"/recruiter/interview-questions/{q['id']}", headers=other, json={"prompt": "Hijack attempt on this question"}).status_code == 404
    assert client.get(url, headers=other).status_code == 404
    assert client.delete(f"/recruiter/interview-questions/{q['id']}", headers=rec).status_code == 204
    assert len(client.get(url, headers=rec).json()["questions"]) == 3
    assert client.get(url, headers=new_seeker(client, "iq@test.dev", "Iq Seeker")).status_code == 403


def test_course_videos_exercises_and_admin_review(client):
    admin, p = login(client, ADMIN), login(client, PRIYA)
    vid = client.post("/admin/media/video", headers=admin, files={"file": ("m.mp4", MP4, "video/mp4")})
    assert vid.status_code == 200 and vid.json()["url"].startswith("/files/videos/")
    assert client.get(vid.json()["url"]).status_code == 200
    assert client.post("/admin/media/video", headers=admin, files={"file": ("m.exe", b"MZ" + b"0" * 30, "video/mp4")}).status_code == 400
    assert client.post("/admin/media/video", headers=p, files={"file": ("m.mp4", MP4, "video/mp4")}).status_code == 403
    img = client.post("/admin/media/image", headers=admin, files={"file": ("a.png", __import__("tests.test_v3", fromlist=["png"]).png(), "image/png")})
    assert img.status_code == 200
    mods = [{"title": "Intro", "video_url": vid.json()["url"], "exercise": {"title": "Hello API", "instructions": "Build a /health endpoint and paste the code."},
             "lessons": [{"title": "Welcome", "content": "Hi", "minutes": 4, "video_url": vid.json()["url"]}]},
            {"title": "Deep dive", "video_url": None, "exercise": {"title": "Query", "instructions": "Write a JOIN."}, "lessons": [{"title": "Joins", "content": "x"}]}]
    body = {"title": "FastAPI Basics 2", "category": "Backend", "price_paise": 0, "modules": mods}
    c = client.post("/admin/courses", headers=admin, json=body)
    assert c.status_code == 201
    cid = c.json()["id"]
    assert client.post("/admin/courses", headers=admin, json={**body, "modules": [{"title": "x", "video_url": "javascript:alert(1)"}]}).status_code == 422
    full = client.get(f"/admin/courses/{cid}", headers=admin).json()
    assert full["modules"][0]["exercise"]["title"] == "Hello API" and full["modules"][0]["video_url"].startswith("/files/videos/")
    assert client.get(f"/admin/courses/{cid}", headers=p).status_code == 403

    # not enrolled: later modules' videos / exercises are hidden, submissions refused
    assert client.post(f"/courses/{cid}/modules/0/submit", headers=p, json={"answer": "print('x')"}).status_code == 403
    assert client.post(f"/courses/{cid}/enroll", headers=p).status_code == 201
    d = client.get(f"/courses/{cid}", headers=p).json()
    assert d["modules"][0]["video_url"] and d["modules"][0]["exercise"]["instructions"] and d["modules"][0]["lessons"][0]["video_url"]
    assert client.post(f"/courses/{cid}/modules/1/submit", headers=p, json={"answer": "x"}).status_code == 422  # too short
    sub = client.post(f"/courses/{cid}/modules/0/submit", headers=p, json={"answer": "@app.get('/health')\ndef h(): return {'ok': True}", "link": "https://github.com/x/y"})
    assert sub.status_code == 201 and sub.json()["status"] == "submitted"
    assert client.post(f"/courses/{cid}/modules/9/submit", headers=p, json={"answer": "whatever it is"}).status_code == 404
    again = client.post(f"/courses/{cid}/modules/0/submit", headers=p, json={"answer": "Improved health endpoint answer"})  # resubmit before review
    assert again.status_code == 201 and again.json()["id"] == sub.json()["id"]
    assert client.get(f"/courses/{cid}", headers=p).json()["modules"][0]["submission"]["status"] == "submitted"

    # the admin sees it and reviews it; the student is notified
    assert any(n["title"] == "New exercise submission" for n in _notes(client, admin))
    lst = client.get("/admin/submissions", params={"status": "submitted", "course_id": cid}, headers=admin).json()
    assert len(lst) == 1 and lst[0]["student"] == "Priya Test" and lst[0]["exercise"].startswith("Build a /health")
    assert client.get("/admin/submissions", headers=p).status_code == 403
    rv = client.put(f"/admin/submissions/{lst[0]['id']}", headers=admin, json={"score": 88, "feedback": "Great work, add tests next."})
    assert rv.status_code == 200 and rv.json()["status"] == "reviewed" and rv.json()["score"] == 88
    assert client.put("/admin/submissions/999999", headers=admin, json={"score": 1, "feedback": "no"}).status_code == 404
    assert client.put(f"/admin/submissions/{lst[0]['id']}", headers=admin, json={"score": 101, "feedback": "no"}).status_code == 422
    mine = client.get(f"/courses/{cid}", headers=p).json()["modules"][0]["submission"]
    assert mine["score"] == 88 and "tests" in mine["feedback"]
    assert any("reviewed" in n["title"] for n in _notes(client, p))
    assert client.post(f"/courses/{cid}/modules/0/submit", headers=p, json={"answer": "Trying to overwrite a passed one"}).status_code == 409
    assert client.get("/admin/submissions", params={"status": "reviewed"}, headers=admin).json()


def _notes(client, h):
    n = client.get("/notifications", headers=h).json()
    return n["items"] if isinstance(n, dict) else n


def test_career_guides_and_purchase_congratulation(client):
    admin, p = login(client, ADMIN), login(client, PRIYA)
    vid = client.post("/admin/media/video", headers=admin, files={"file": ("g.webm", WEBM0, "video/webm")}).json()["url"]
    free = client.post("/admin/career/guides", headers=admin, json={"title": "Crack your first interview", "category": "Interviews", "summary": "Basics",
                                                                     "body": "Prepare stories.", "video_url": vid}).json()
    prem = client.post("/admin/career/guides", headers=admin, json={"title": "Salary negotiation masterclass", "category": "Offers", "body": "Secret body",
                                                                     "video_url": vid, "is_premium": True}).json()
    draft = client.post("/admin/career/guides", headers=admin, json={"title": "Hidden draft guide", "is_published": False}).json()
    assert client.post("/admin/career/guides", headers=p, json={"title": "Nope nope"}).status_code == 403
    assert client.post("/admin/career/guides", headers=admin, json={"title": "Bad", "video_url": "ftp://x"}).status_code == 422
    lst = client.get("/career/guides", headers=p).json()
    ids = {g["id"]: g for g in lst["guides"]}
    assert free["id"] in ids and prem["id"] in ids and draft["id"] not in ids
    assert ids[prem["id"]]["locked"] is True and ids[free["id"]]["locked"] is False
    assert client.get(f"/career/guides/{free['id']}", headers=p).json()["video_url"] == vid
    locked = client.get(f"/career/guides/{prem['id']}", headers=p).json()
    assert locked["locked"] and locked["video_url"] is None and locked["body"] is None
    assert client.get(f"/career/guides/{draft['id']}", headers=p).status_code == 404

    # buying Career Pro shows a congratulation and unlocks the premium guide
    o = client.post("/billing/checkout", json={"product_code": "career_pro"}, headers=p).json()
    assert o["congrats"] is None
    paid = client.post(f"/billing/orders/{o['id']}/test-pay", json={"success": True}, headers=p).json()
    assert paid["status"] == "paid" and paid["congrats"]["headline"].startswith("You have successfully purchased")
    unlocked = client.get(f"/career/guides/{prem['id']}", headers=p).json()
    assert unlocked["locked"] is False and unlocked["body"] == "Secret body" and unlocked["video_url"] == vid
    assert any(n["title"] == "Congratulations on your purchase!" for n in _notes(client, p))
    # admin CRUD
    assert len(client.get("/admin/career/guides", headers=admin).json()) >= 3
    up = client.put(f"/admin/career/guides/{draft['id']}", headers=admin, json={"title": "Now published guide", "is_published": True})
    assert up.status_code == 200 and up.json()["is_published"] is True
    assert client.delete(f"/admin/career/guides/{draft['id']}", headers=admin).status_code == 204
    assert client.delete(f"/admin/career/guides/{draft['id']}", headers=admin).status_code == 404
    assert client.put("/admin/career/guides/99999", headers=admin, json={"title": "Does not exist"}).status_code == 404


def test_video_ads_and_multiple_feed_ads(client):
    admin, p = login(client, ADMIN), login(client, PRIYA)
    vid = client.post("/admin/media/video", headers=admin, files={"file": ("ad.mp4", MP4, "video/mp4")}).json()["url"]
    ids = []
    for i in range(4):
        r = client.post("/admin/ads", headers=admin, json={"title": f"Video ad {i}", "body": "Watch", "video_url": vid if i == 0 else None, "placement": "feed", "audience": "job_seeker"})
        assert r.status_code == 201 and r.json()["video_url"] == (vid if i == 0 else None)
        ids.append(r.json()["id"])
    assert client.post("/admin/ads", headers=admin, json={"title": "Bad video", "video_url": "javascript:x"}).status_code == 422
    feed = client.get("/ads", params={"placement": "feed", "limit": 6}, headers=p).json()
    assert len(feed) >= 4 and any(a["video_url"] == vid for a in feed)
    assert len(client.get("/ads", params={"placement": "feed", "limit": 2}, headers=p).json()) == 2
    assert client.get("/ads", params={"limit": 99}, headers=p).status_code == 422


def test_profile_featured_services_activity(client):
    p, k = login(client, PRIYA), login(client, "karthik@test.dev")
    vid = client.post("/posts/video", headers=p, files={"file": ("v.mp4", MP4, "video/mp4")}).json()["url"]
    img = client.post("/posts/image", headers=p, files={"file": ("a.png", __import__("tests.test_v3", fromlist=["png"]).png(), "image/png")}).json()["url"]
    f = client.post("/users/me/featured_items", headers=p, json={"title": "My demo reel", "text": "A walkthrough of my API project.", "image_url": img,
                                                                  "video_url": vid, "link_url": "https://example.com/demo"})
    assert f.status_code == 201 and f.json()["video_url"] == vid and f.json()["image_url"] == img
    assert client.post("/users/me/featured_items", headers=p, json={"title": "Bad", "video_url": "javascript:alert(1)"}).status_code == 422
    assert client.post("/users/me/featured_items", headers=p, json={"title": "x"}).status_code == 422
    assert client.put(f"/users/me/featured_items/{f.json()['id']}", headers=p, json={"title": "Demo reel v2", "text": "Updated"}).json()["title"] == "Demo reel v2"
    s = client.post("/users/me/services", headers=p, json={"title": "Backend API development", "description": "FastAPI + PostgreSQL builds.", "price_text": "From ₹5,000"})
    assert s.status_code == 201
    mine = client.get("/users/me", headers=p).json()
    assert [x["title"] for x in mine["featured_items"]] == ["Demo reel v2"] and mine["services"][0]["price_text"] == "From ₹5,000"
    pid = mine["id"]
    # others see them on the public profile; they cannot edit them
    pub = client.get(f"/users/{pid}", headers=k).json()
    assert pub["featured_items"] and pub["services"]
    assert client.put(f"/users/me/services/{s.json()['id']}", headers=k, json={"title": "Hijack"}).status_code == 404
    # activity
    post = client.post("/posts", headers=p, json={"content": "Shipping my new API today #fastapi"}).json()
    client.post(f"/posts/{post['id']}/comments", headers=k, json={"content": "Congrats!"})
    client.post(f"/posts/{post['id']}/like", headers=p)
    act = client.get(f"/users/{pid}/activity", params={"kind": "posts"}, headers=k).json()
    assert act["items"] and act["items"][0]["post"]["content"].startswith("Shipping")
    kid = client.get("/users/me", headers=k).json()["id"]
    assert client.get(f"/users/{kid}/activity", params={"kind": "comments"}, headers=p).json()["items"][0]["text"] == "Congrats!"
    assert client.get(f"/users/{pid}/activity", params={"kind": "likes"}, headers=p).json()["items"]
    assert client.get(f"/users/{pid}/activity", params={"kind": "bogus"}, headers=k).status_code == 422
    assert client.get("/users/999999/activity", headers=k).status_code == 404
    assert client.delete(f"/users/me/featured_items/{f.json()['id']}", headers=p).status_code == 204
    assert client.delete(f"/users/me/services/{s.json()['id']}", headers=p).status_code == 204
