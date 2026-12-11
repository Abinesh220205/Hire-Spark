"""Functional tests for the endpoints not covered elsewhere (see test_zz_coverage for the enforcement)."""
from .conftest import RESUME_TEXT, login, make_resume
from .test_extended import DOCX, fresh_job
from .test_gaps import reg


def _applied(client, email, name, rec):
    k = reg(client, email, name)
    client.post("/users/me/resume", headers=k, files={"file": ("r.docx", make_resume(RESUME_TEXT), DOCX)})
    job = fresh_job(client, rec, f"Endpoint Test {name}")
    app_id = client.post("/applications", headers=k, json={"job_id": job["id"]}).json()["id"]
    return k, job, app_id


def test_save_job_toggle_and_saved_list(client):
    k = reg(client, "saver@test.dev", "Sav Er")
    rec = login(client, "hr@novacore.dev")
    job = fresh_job(client, rec, "Saveable Role")
    assert client.post(f"/jobs/{job['id']}/save", headers=k).status_code == 200
    assert job["id"] in [j["id"] for j in client.get("/jobs/saved/me", headers=k).json()]
    client.post(f"/jobs/{job['id']}/save", headers=k)  # toggles off
    assert job["id"] not in [j["id"] for j in client.get("/jobs/saved/me", headers=k).json()]
    assert client.post("/jobs/999999/save", headers=k).status_code == 404


def test_recruiter_can_open_resume_report_and_interview_view(client):
    rec = login(client, "hr@novacore.dev")
    k, job, app_id = _applied(client, "viewer@test.dev", "View Er", rec)
    r = client.get(f"/applications/{app_id}/resume", headers=rec)
    assert r.status_code == 200
    assert client.get(f"/applications/{app_id}/resume", headers=k).status_code == 403  # candidates use /users/me/resume
    other = reg(client, "rec88@test.dev", "Rec Eight", role="recruiter", company_name="Eight Co")
    assert client.get(f"/applications/{app_id}/resume", headers=other).status_code == 404
    assert client.get(f"/assessments/applications/{app_id}/report", headers=rec).json() == []  # no attempts yet
    assert client.get(f"/assessments/applications/{app_id}/report", headers=other).status_code == 404
    assert client.get(f"/interviews/application/{app_id}", headers=rec).status_code == 404  # not started
    # start the interview (recruiter override of the stage), then log a proctoring violation
    client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": "ai_interview", "note": "override"})
    iv = client.post(f"/interviews/start/{app_id}", headers=k).json()
    v = client.post(f"/interviews/{iv['id']}/violation", headers=k, json={"kind": "tab_switch", "detail": "left tab"})
    assert v.status_code == 200 and v.json()["count"] == 1 and v.json()["should_terminate"] is False
    assert client.post(f"/interviews/{iv['id']}/violation", headers=k, json={"kind": "bogus"}).status_code == 422
    view = client.get(f"/interviews/application/{app_id}", headers=rec).json()
    assert view["violations"][0]["kind"] == "tab_switch"
    assert client.get(f"/interviews/application/{app_id}", headers=other).status_code == 404


def test_comments_listing_notifications_read_all(client):
    a, b = reg(client, "c1@test.dev", "Comm One"), reg(client, "c2@test.dev", "Comm Two")
    post = client.post("/posts", headers=a, json={"content": "Discuss: monoliths vs microservices"}).json()
    assert client.get(f"/posts/{post['id']}/comments", headers=b).json() == []
    client.post(f"/posts/{post['id']}/comments", headers=b, json={"content": "Start with a monolith."})
    got = client.get(f"/posts/{post['id']}/comments", headers=a).json()
    assert len(got) == 1 and got[0]["author"]["full_name"] == "Comm Two"
    assert client.post("/posts/99999/comments", headers=a, json={"content": "x"}).status_code == 404
    assert any(n["is_read"] is False for n in client.get("/notifications", headers=a).json())
    assert client.post("/notifications/read-all", headers=a).json() == {"ok": True}
    assert all(n["is_read"] for n in client.get("/notifications", headers=a).json())


def test_admin_user_and_report_moderation(client):
    admin = login(client, "root@test.dev")
    u = reg(client, "mod@test.dev", "Mod Target")
    uid = client.get("/users/me", headers=u).json()["id"]
    assert client.patch(f"/admin/users/{uid}?active=false", headers=admin).json()["is_active"] is False
    assert client.get("/users/me", headers=u).status_code in (401, 403)  # deactivated accounts are locked out
    assert client.patch(f"/admin/users/{uid}?active=true", headers=admin).json()["is_active"] is True
    assert client.patch("/admin/users/999999?active=false", headers=admin).status_code == 404
    admin_id = client.get("/users/me", headers=admin).json()["id"]
    assert client.patch(f"/admin/users/{admin_id}?active=false", headers=admin).status_code == 409
    assert client.patch(f"/admin/users/{uid}?active=false", headers=u).status_code == 403
    k = reg(client, "reporter@test.dev", "Rep Orter")
    assert client.post("/reports", headers=k, json={"target_type": "user", "target_id": uid, "reason": "Spam messages"}).status_code == 201
    assert client.post("/reports", headers=k, json={"target_type": "alien", "target_id": 1, "reason": "Nonsense type"}).status_code == 422
    rid = client.get("/admin/reports", headers=admin).json()[0]["id"]
    assert client.patch(f"/admin/reports/{rid}?status=resolved", headers=admin).json()["status"] == "resolved"
    assert client.patch(f"/admin/reports/{rid}?status=weird", headers=admin).status_code == 422
    assert client.patch("/admin/reports/999999?status=resolved", headers=admin).status_code == 404
