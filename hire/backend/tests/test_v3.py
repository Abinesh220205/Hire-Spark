"""Network, profile, settings, groups, ads, payments, learning and recruiter-report features."""
import io

from PIL import Image

from .conftest import login


def png() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (80, 80), (30, 90, 200)).save(b, "PNG")
    return b.getvalue()


def me(client, h):
    return client.get("/users/me", headers=h).json()


PRIYA, KARTHIK, NOVA, ADMIN = "priya@test.dev", "karthik@test.dev", "hr@novacore.dev", "admin@hirespark.dev"


def test_network_search_followers_connections_messaging(client):
    p, k = login(client, PRIYA), login(client, KARTHIK)
    pid, kid = me(client, p)["id"], me(client, k)["id"]
    r = client.get("/search", params={"q": "Karthik"}, headers=p)
    assert r.status_code == 200 and any(x["user_id"] == kid for x in r.json()["people"]), r.text
    cname = client.get("/companies/1", headers=p).json()["company"]["name"]
    assert client.get("/search", params={"q": cname.split()[0], "type": "companies"}, headers=p).json()["companies"]
    assert client.post(f"/follow/{kid}", headers=p).status_code == 201
    assert any(x["user_id"] == pid for x in client.get(f"/users/{kid}/followers", headers=k).json())
    assert any(x["user_id"] == kid for x in client.get(f"/users/{pid}/following", headers=p).json())
    assert client.post(f"/connections/{kid}", headers=p).status_code in (201, 409)  # may already be connected from earlier tests
    client.patch(f"/connections/{pid}", headers=k)
    assert any(x["user_id"] == kid for x in client.get(f"/users/{pid}/connections", headers=p).json())
    net = client.get("/network", headers=p).json()
    assert net["counts"]["connections"] >= 1 and net["counts"]["following"] >= 1
    # message a connection; the notification deep-links to the chat
    assert client.post("/messages", json={"recipient_id": kid, "body": "Hi Karthik"}, headers=p).status_code == 201
    n = client.get("/notifications", params={"kind": "message"}, headers=k).json()
    items = n["items"] if isinstance(n, dict) else n
    assert items and items[0]["link"] == f"/messages?user={pid}"
    assert client.get("/notifications/unread-count", headers=k).json()["messages"] >= 1
    nid = items[0]["id"]
    assert client.post(f"/notifications/{nid}/read", headers=k).status_code == 200
    assert client.delete(f"/notifications/{nid}", headers=k).status_code == 204
    # company follow list
    cid = 1
    client.post(f"/companies/{cid}/follow", headers=p)
    assert any(c["id"] == cid for c in client.get("/companies/following", headers=p).json())
    # remove connection
    assert client.delete(f"/connections/{kid}", headers=p).status_code == 200
    client.post(f"/connections/{kid}", headers=p)  # restore for later tests
    client.patch(f"/connections/{pid}", headers=k)


def test_profile_sections_views_and_paid_insights(client):
    p, k = login(client, PRIYA), login(client, KARTHIK)
    pid = me(client, p)["id"]
    e = client.post("/users/me/education", json={"institution": "ABC College", "degree": "B.E.", "grade_type": "cgpa", "score": 8.4, "grade_max": 10}, headers=p)
    assert e.status_code == 201, e.text
    eid = e.json()["id"]
    bad = client.post("/users/me/education", json={"institution": "ABC", "degree": "B.E.", "grade_type": "percentage", "score": 140}, headers=p)
    assert bad.status_code == 422
    assert client.put(f"/users/me/education/{eid}", json={"institution": "ABC College", "degree": "B.E.", "grade_type": "percentage", "score": 82.5}, headers=p).status_code == 200
    ex = client.post("/users/me/experience", json={"company": "X", "title": "Intern"}, headers=p).json()["id"]
    pr = client.post("/users/me/projects", json={"title": "Job Portal"}, headers=p).json()["id"]
    ce = client.post("/users/me/certifications", json={"name": "AWS CP"}, headers=p).json()["id"]
    assert client.put(f"/users/me/experience/{ex}", json={"company": "X", "title": "Developer"}, headers=p).status_code == 200
    assert client.put(f"/users/me/projects/{pr}", json={"title": "Job Portal API"}, headers=p).status_code == 200
    assert client.put(f"/users/me/certifications/{ce}", json={"name": "AWS Cloud Practitioner"}, headers=p).status_code == 200
    # another user views the profile fully
    full = client.get(f"/users/{pid}", headers=k)
    assert full.status_code == 200
    views = client.get("/users/me/views", headers=p).json()
    assert views["total"] >= 1 and views["unlocked"] is False and views["viewers"] == []
    # buy insights (test gateway) -> named viewers
    o = client.post("/billing/checkout", json={"product_code": "profile_insights"}, headers=p).json()
    assert o["test_mode"] is True
    assert client.post(f"/billing/orders/{o['id']}/test-pay", json={"success": True}, headers=p).json()["status"] == "paid"
    v2 = client.get("/users/me/views", headers=p).json()
    assert v2["unlocked"] is True and v2["viewers"]
    for kind, i in (("education", eid), ("experience", ex), ("projects", pr), ("certifications", ce)):
        assert client.delete(f"/users/me/{kind}/{i}", headers=p).status_code == 204


def test_posts_save_share_and_media(client):
    p, k = login(client, PRIYA), login(client, KARTHIK)
    kid = me(client, k)["id"]
    post = client.post("/posts", json={"content": "Hello network #python"}, headers=k).json()
    pid = post["id"]
    assert client.get(f"/posts/{pid}", headers=p).status_code == 200
    s = client.post(f"/posts/{pid}/save", headers=p)
    assert s.status_code in (200, 201)
    assert any(x["id"] == pid for x in client.get("/posts/saved/me", headers=p).json())
    sh = client.post(f"/posts/{pid}/share", json={"user_ids": [kid], "note": "look"}, headers=p)
    assert sh.status_code in (200, 201), sh.text
    client.post(f"/posts/{pid}/save", headers=p)  # toggles off
    assert not any(x["id"] == pid for x in client.get("/posts/saved/me", headers=p).json())


def test_settings_and_password(client):
    h = login(client, KARTHIK)
    s = client.get("/settings", headers=h).json()
    assert "notifications" in s and "privacy" in s
    r = client.put("/settings", json={"notifications": {"marketing": False}, "privacy": {"show_viewer_identity": False}}, headers=h)
    assert r.status_code == 200 and r.json()["privacy"]["show_viewer_identity"] is False
    client.put("/settings", json={"privacy": {"show_viewer_identity": True}}, headers=h)
    assert client.post("/settings/password", json={"current_password": "wrong", "new_password": "NewPass@12345"}, headers=h).status_code in (400, 401, 403)
    # a throwaway account for password change + deactivate
    reg = client.post("/auth/register", json={"email": "temp@test.dev", "password": "Password@123", "full_name": "Temp User"})
    t = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert client.post("/settings/password", json={"current_password": "Password@123", "new_password": "NewPass@12345"}, headers=t).status_code == 200
    assert client.post("/settings/deactivate", json={"password": "NewPass@12345"}, headers=t).status_code == 200
    assert client.get("/users/me", headers=t).status_code == 401


def test_groups(client):
    p, k = login(client, PRIYA), login(client, KARTHIK)
    pid, kid = me(client, p)["id"], me(client, k)["id"]
    g = client.post("/groups", json={"name": "Study Circle", "member_ids": [kid]}, headers=p)
    assert g.status_code == 201, g.text
    gid = g.json()["id"]
    assert any(x["id"] == gid for x in client.get("/groups", headers=k).json())
    assert client.get(f"/groups/{gid}", headers=k).status_code == 200
    assert client.patch(f"/groups/{gid}", json={"name": "Study Circle 2"}, headers=p).status_code == 200
    assert client.post(f"/groups/{gid}/messages", json={"body": "Hello all"}, headers=k).status_code == 201
    msgs = client.get(f"/groups/{gid}/messages", headers=p).json()
    assert any(m["body"] == "Hello all" for m in (msgs["items"] if isinstance(msgs, dict) else msgs))
    n = client.get("/notifications", headers=p).json()
    assert any(f"/messages?group={gid}" == x["link"] for x in (n["items"] if isinstance(n, dict) else n))
    reg = client.post("/auth/register", json={"email": "grp@test.dev", "password": "Password@123", "full_name": "Group Outsider"})
    outsider = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    oid = me(client, outsider)["id"]
    assert client.post(f"/groups/{gid}/members", json={"user_ids": [oid]}, headers=p).status_code == 422  # not connected yet
    client.post(f"/connections/{oid}", headers=p)
    client.patch(f"/connections/{pid}", headers=outsider)
    assert client.post(f"/groups/{gid}/members", json={"user_ids": [oid]}, headers=p).status_code == 201
    assert client.get(f"/groups/{gid}/messages", headers=login(client, NOVA)).status_code in (403, 404)
    assert client.delete(f"/groups/{gid}/members/{oid}", headers=p).status_code in (200, 204)


def test_admin_badges_company_images_and_ads(client):
    a, nova, p = login(client, ADMIN), login(client, NOVA), login(client, PRIYA)
    cat = client.get("/admin/badges", headers=a).json()
    code = next(b["code"] for b in cat if b["awardable"])
    cid = 1
    assert client.put(f"/admin/companies/{cid}/badges/{code}", headers=a).status_code == 201
    assert client.put(f"/admin/companies/{cid}/badges/verified", headers=a).status_code == 422
    page = client.get(f"/companies/{cid}", headers=p).json()
    assert any(b["code"] == code for b in page["badges"])
    assert client.delete(f"/admin/companies/{cid}/badges/{code}", headers=a).status_code == 204
    for kind in ("logo", "cover"):
        r = client.post(f"/companies/{cid}/{kind}", headers=nova, files={"file": ("x.png", png(), "image/png")})
        assert r.status_code == 200, r.text
    # ads
    img = client.post("/admin/ads/image", headers=a, files={"file": ("ad.png", png(), "image/png")})
    assert img.status_code == 200
    ad = client.post("/admin/ads", json={"title": "Platform sale", "body": "Half price", "audience": "all", "image_url": img.json()["url"]}, headers=a)
    assert ad.status_code == 201, ad.text
    aid = ad.json()["id"]
    assert any(x["id"] == aid for x in client.get("/ads", headers=p).json())
    assert client.post(f"/ads/{aid}/click", headers=p).status_code in (200, 204)
    assert client.get("/admin/ads", headers=a).status_code == 200
    assert client.put(f"/admin/ads/{aid}", json={"title": "Platform sale!", "audience": "recruiter"}, headers=a).status_code == 200
    assert not any(x["id"] == aid for x in client.get("/ads", headers=p).json())
    assert client.delete(f"/admin/ads/{aid}", headers=a).status_code == 204
    assert client.get("/admin/ads", headers=p).status_code == 403


def test_billing_catalog_checkout_receipt_and_admin(client):
    p, nova, a = login(client, PRIYA), login(client, NOVA), login(client, ADMIN)
    cat = client.get("/billing/catalog", headers=p).json()
    assert cat["test_mode"] and {x["code"] for x in cat["products"]} >= {"profile_boost", "resume_pro", "career_pro"}
    assert {x["code"] for x in client.get("/billing/catalog", headers=nova).json()["products"]} == {"hiring_monthly", "hiring_yearly"}
    assert client.post("/billing/checkout", json={"product_code": "hiring_monthly"}, headers=p).status_code == 403
    assert client.post("/billing/checkout", json={"product_code": "nope"}, headers=p).status_code == 404
    o = client.post("/billing/checkout", json={"product_code": "profile_boost"}, headers=p).json()
    # failed payment grants nothing
    assert client.post(f"/billing/orders/{o['id']}/test-pay", json={"success": False}, headers=p).json()["status"] == "failed"
    assert client.get(f"/billing/orders/{o['id']}/receipt.pdf", headers=p).status_code == 409
    o2 = client.post("/billing/checkout", json={"product_code": "profile_boost"}, headers=p).json()
    assert client.post(f"/billing/orders/{o2['id']}/test-pay", json={"success": True}, headers=login(client, KARTHIK)).status_code == 404
    paid = client.post(f"/billing/orders/{o2['id']}/test-pay", json={"success": True}, headers=p).json()
    assert paid["status"] == "paid" and paid["invoice_no"].startswith("HS-")
    again = client.post(f"/billing/orders/{o2['id']}/test-pay", json={"success": True}, headers=p).json()  # idempotent
    assert again["invoice_no"] == paid["invoice_no"]
    pdf = client.get(f"/billing/orders/{o2['id']}/receipt.pdf", headers=p)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    ents = client.get("/billing/entitlements", headers=p).json()["entitlements"]
    assert sum(1 for e in ents if e["code"] == "profile_boost") == 1
    assert len(client.get("/billing/orders", headers=p).json()) >= 2
    assert client.post(f"/billing/orders/{o2['id']}/verify", json={"razorpay_payment_id": "x", "razorpay_signature": "y"}, headers=p).status_code == 409
    assert client.post("/billing/webhook", content=b"{}").status_code == 404
    # boosted profile is flagged featured in search
    kid = me(client, p)["id"]
    res = client.get("/search", params={"q": "Priya"}, headers=login(client, KARTHIK)).json()["people"]
    assert any(x["user_id"] == kid and x["featured"] for x in res)
    # recruiter entitlements and job limit info
    ce = client.get("/billing/entitlements", headers=nova).json()["company_jobs"]
    assert ce["has_plan"] is True
    # admin
    prods = client.get("/admin/products", headers=a).json()
    assert prods and client.put("/admin/products/resume_pro", json={"name": "Resume Maker Pro", "price_paise": 24900}, headers=a).status_code == 200
    assert next(x for x in client.get("/billing/catalog", headers=p).json()["products"] if x["code"] == "resume_pro")["price_paise"] == 24900
    assert client.get("/admin/orders", headers=a).status_code == 200
    rev = client.get("/admin/revenue", headers=a).json()
    assert rev["total_paise"] >= 19900
    assert client.get("/admin/revenue", headers=p).status_code == 403


def test_free_company_job_limit(client):
    reg = client.post("/auth/register", json={"email": "newco@test.dev", "password": "Password@123", "full_name": "New Co", "role": "recruiter", "company_name": "NewCo Labs"})
    assert reg.status_code == 201, reg.text
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    body = {"title": "Dev", "description": "x" * 60, "location": "Chennai", "work_mode": "remote", "employment_type": "full_time",
            "experience_level": "fresher", "skills": ["Python"]}
    codes = [client.post("/jobs", json={**body, "title": f"Dev {i}"}, headers=h).status_code for i in range(4)]
    assert codes[:3] == [201, 201, 201] and codes[3] == 402, codes
    o = client.post("/billing/checkout", json={"product_code": "hiring_monthly"}, headers=h).json()
    client.post(f"/billing/orders/{o['id']}/test-pay", json={"success": True}, headers=h)
    assert client.post("/jobs", json={**body, "title": "Dev 5"}, headers=h).status_code == 201


def test_courses(client):
    p, a = login(client, PRIYA), login(client, ADMIN)
    data = client.get("/courses", headers=p).json()
    free = next(c for c in data["courses"] if c["price_paise"] == 0)
    paid = next(c for c in data["courses"] if c["price_paise"] > 0)
    assert client.get("/courses", params={"q": "SQL"}, headers=p).json()["courses"]
    d = client.get(f"/courses/{paid['id']}", headers=p).json()
    assert d["modules"][1]["lessons"][0]["locked"] is True and d["modules"][1]["lessons"][0]["content"] is None
    assert client.post(f"/courses/{paid['id']}/enroll", headers=p).status_code == 402
    assert client.post(f"/courses/{free['id']}/enroll", headers=p).status_code == 201
    r = client.post(f"/courses/{free['id']}/progress", json={"lesson": "0.0"}, headers=p).json()
    assert r["progress"] > 0
    assert client.post(f"/courses/{free['id']}/progress", json={"lesson": "9.9"}, headers=p).status_code == 422
    o = client.post("/billing/checkout", json={"product_code": f"course:{paid['id']}"}, headers=p).json()
    client.post(f"/billing/orders/{o['id']}/test-pay", json={"success": True}, headers=p)
    assert client.get(f"/courses/{paid['id']}", headers=p).json()["modules"][1]["lessons"][0]["content"]
    assert {c["id"] for c in client.get("/courses/mine", headers=p).json()} >= {free["id"], paid["id"]}
    assert client.post("/billing/checkout", json={"product_code": f"course:{paid['id']}"}, headers=p).status_code == 409
    # admin pricing
    assert client.get("/admin/courses", headers=a).status_code == 200
    new = client.post("/admin/courses", json={"title": "Git Basics", "category": "Engineering", "price_paise": 9900,
                                              "modules": [{"title": "M1", "lessons": [{"title": "L1", "content": "c", "minutes": 4}]}]}, headers=a)
    assert new.status_code == 201
    cid = new.json()["id"]
    assert client.put(f"/admin/courses/{cid}", json={"title": "Git Basics", "category": "Engineering", "price_paise": 0, "modules": []}, headers=a).json()["price_paise"] == 0
    assert client.delete(f"/admin/courses/{cid}", headers=a).status_code == 204
    assert client.post("/admin/courses", json={"title": "x", "category": "y"}, headers=p).status_code == 403


def test_career_guidance(client):
    k = login(client, KARTHIK)
    assert "Backend Developer" in client.get("/career/roles", headers=k).json()
    st = client.get("/career/status", headers=k).json()
    assert st["can_generate"] and not st["pro"]
    r = client.post("/career/report", json={"target_role": "backend developer"}, headers=k)
    assert r.status_code == 201, r.text
    rep = r.json()
    assert rep["target_role"] == "Backend Developer" and rep["plan"] and 0 <= rep["match_percent"] <= 100
    assert client.post("/career/report", json={"target_role": "Data Analyst"}, headers=k).status_code == 402
    o = client.post("/billing/checkout", json={"product_code": "career_pro"}, headers=k).json()
    client.post(f"/billing/orders/{o['id']}/test-pay", json={"success": True}, headers=k)
    assert client.post("/career/report", json={"target_role": "Data Analyst"}, headers=k).status_code == 201
    assert len(client.get("/career/reports", headers=k).json()) == 2


def test_resume_maker(client):
    p = login(client, PRIYA)
    pre = client.get("/resumes/prefill", headers=p).json()
    assert pre["name"] == "Priya Test"
    acc = client.get("/resumes/access", headers=p).json()
    assert acc["pro"] is False
    r = client.post("/resumes", json={"title": "My CV", "template": "classic", "data": pre}, headers=p)
    assert r.status_code == 201
    rid = r.json()["id"]
    # every template is free to use; unknown ones are rejected
    for t in ("modern", "executive", "elegant", "creative", "minimal", "tech", "compact"):
        fr = client.post("/resumes", json={"title": f"T {t}", "template": t, "data": pre}, headers=p)
        assert fr.status_code == 201, t
        client.delete(f"/resumes/{fr.json()['id']}", headers=p)
    assert client.post("/resumes", json={"title": "Bad", "template": "nope", "data": {}}, headers=p).status_code == 422
    assert len(acc["templates"]) == 8
    assert client.get("/resumes", headers=p).json()
    assert client.get(f"/resumes/{rid}", headers=p).status_code == 200
    assert client.put(f"/resumes/{rid}", json={"title": "My CV v2", "template": "classic", "data": {**pre, "summary": "<b>Hi</b> & bye"}}, headers=p).status_code == 200
    pdf = client.get(f"/resumes/{rid}/pdf", headers=p)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    from app.routers.learning import render_resume_pdf
    assert len(render_resume_pdf("classic", pre, True)) != len(render_resume_pdf("classic", pre, False))  # watermark only when unpaid
    assert client.get(f"/resumes/{rid}", headers=login(client, KARTHIK)).status_code == 404
    o = client.post("/billing/checkout", json={"product_code": "resume_pro"}, headers=p).json()
    paid = client.post(f"/billing/orders/{o['id']}/test-pay", json={"success": True}, headers=p).json()
    assert paid["congrats"]["title"] == "Congratulations!" and "watermark" in paid["congrats"]["message"]
    assert client.get("/resumes/access", headers=p).json()["watermark_free"] is True
    assert client.put(f"/resumes/{rid}", json={"title": "x", "template": "executive", "data": pre}, headers=p).status_code == 200
    assert client.get(f"/resumes/{rid}/pdf", headers=p).status_code == 200
    assert client.delete(f"/resumes/{rid}", headers=p).status_code == 204


def test_recruiter_leaderboards_filters_exports_talent(client):
    nova = login(client, NOVA)
    jid = client.get("/recruiter/overview", headers=nova).json()["jobs"][0]["job_id"]
    lb = client.get(f"/recruiter/jobs/{jid}/leaderboards", headers=nova)
    assert lb.status_code == 200 and set(lb.json()) == {"overall", "aptitude", "technical", "interview"}
    c = client.get(f"/recruiter/jobs/{jid}/candidates", params={"q": "a", "min_percentage": 10, "test": "aptitude", "sort": "name"}, headers=nova)
    assert c.status_code == 200 and "candidates" in c.json()
    assert client.get(f"/recruiter/jobs/{jid}/candidates", params={"sort": "bogus"}, headers=nova).status_code == 422
    assert client.get("/recruiter/top-performers", headers=nova).status_code == 200
    pdf = client.get(f"/recruiter/jobs/{jid}/export.pdf", params={"report": "aptitude"}, headers=nova)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    x = client.get(f"/recruiter/jobs/{jid}/export.xlsx", params={"report": "leaderboard"}, headers=nova)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert client.get(f"/recruiter/jobs/{jid}/export.pdf", params={"report": "zzz"}, headers=nova).status_code == 422
    t = client.get("/recruiter/talent", headers=nova).json()
    assert t["unlocked"] is True and t["results"]
    assert client.get("/recruiter/talent", headers=login(client, PRIYA)).status_code == 403
