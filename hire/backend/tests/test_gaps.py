"""Trending / follow, recruiter-created questions, expanded bank and the JavaScript runner."""
from app.services import code_runner

from .conftest import RESUME_TEXT, login, make_resume
from .test_extended import DOCX


def reg(client, email, name, **kw):
    r = client.post("/auth/register", json={"email": email, "password": "Password@123", "full_name": name, **kw})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_trending_topics_and_discussions(client):
    h = reg(client, "trend@test.dev", "Trend Setter")
    other = login(client, "priya@test.dev")
    p1 = client.post("/posts", headers=h, json={"content": "Loving #FastAPI and #Python for APIs"}).json()
    client.post("/posts", headers=other, json={"content": "#fastapi tips: use dependency injection"})
    client.post("/posts", headers=other, json={"content": "Email me at a@b.com #123 or C# is fine"})  # not hashtags
    assert p1["tags"] == ["fastapi", "python"]
    client.post(f"/posts/{p1['id']}/like", headers=other)
    client.post(f"/posts/{p1['id']}/comments", headers=other, json={"content": "Great post"})
    t = client.get("/trending", headers=h).json()
    tags = {x["tag"]: x["posts"] for x in t["topics"]}
    assert tags["fastapi"] == 2 and tags["python"] == 1 and "123" not in tags
    assert tags["fastapi"] > tags["python"]
    mine = next(d for d in t["discussions"] if d["id"] == p1["id"])
    assert mine["score"] == 3  # 1 like + 1 comment x2
    scores = [d["score"] for d in t["discussions"]]
    assert scores == sorted(scores, reverse=True)
    tagged = client.get("/posts?tag=fastapi", headers=h).json()
    assert len(tagged) == 2 and all("fastapi" in x["tags"] for x in tagged)
    assert client.get("/posts?tag=%23doesnotexist", headers=h).json() == []


def test_one_way_follow_and_following_feed(client):
    a = reg(client, "fol1@test.dev", "Fol One")
    b = reg(client, "fol2@test.dev", "Fol Two")
    bid = client.get("/users/me", headers=b).json()["id"]
    aid = client.get("/users/me", headers=a).json()["id"]
    client.post("/posts", headers=b, json={"content": "Hello from Fol Two #intro"})
    assert client.get("/posts?scope=following", headers=a).json() == []
    assert client.post(f"/follow/{aid}", headers=a).status_code == 422  # self
    assert client.post("/follow/99999", headers=a).status_code == 404
    admin = login(client, "root@test.dev")
    admin_id = client.get("/users/me", headers=admin).json()["id"]
    assert client.post(f"/follow/{admin_id}", headers=a).status_code == 404  # admins cannot be followed
    assert client.post(f"/follow/{bid}", headers=a).status_code == 201
    assert client.post(f"/follow/{bid}", headers=a).json() == {"following": True}  # idempotent
    feed = client.get("/posts?scope=following", headers=a).json()
    assert feed and all(p["author"]["id"] in (aid, bid) for p in feed) and feed[0]["author"]["following"] is True
    lists = client.get("/follow", headers=a).json()
    assert [u["user_id"] for u in lists["following"]] == [bid]
    assert [u["user_id"] for u in client.get("/follow", headers=b).json()["followers"]] == [aid]
    assert any(n["title"] == "New follower" for n in client.get("/notifications", headers=b).json())
    assert client.get("/search/people?q=Fol Two", headers=a).json()[0]["following"] is True
    assert client.delete(f"/follow/{bid}", headers=a).json() == {"following": False}
    assert client.get("/posts?scope=following", headers=a).json() == []  # no connection either


def test_js_runner(client):
    ok = code_runner.run_code("javascript", "function add(a,b){return a+b}", "add", [{"args": [1, 2], "expected": 3}])
    assert ok["passed"] == 1
    assert code_runner.run_code("javascript", "function add(a,b){while(true){}}", "add", [{"args": [1, 2], "expected": 3}])["passed"] == 0
    sandbox = code_runner.run_code("javascript", "function f(){return typeof require + typeof process}", "f", [{"args": [], "expected": "undefinedundefined"}])
    assert sandbox["passed"] == 1  # no require/process inside the candidate's context


def test_recruiter_custom_questions_flow(client):
    rec, seeker = login(client, "hr@novacore.dev"), login(client, "candidate@hirespark.dev")
    job = client.post("/jobs", headers=rec, json={"title": "Custom Q Engineer", "location": "Chennai", "role_track": "Python Developer",
                                                  "description": "Build and test backend services with Python and SQL.", "skills": ["Python", "SQL"]}).json()
    url = f"/jobs/{job['id']}/questions"
    mcq = {"kind": "technical", "qtype": "mcq", "difficulty": "easy", "prompt": "What does our service mesh sidecar do?",
           "options": ["Routes traffic", "Stores data", "Renders UI"], "correct_index": 0}
    # technical rounds never contain multiple choice or fill in the blank
    r = client.post(url, headers=rec, json=mcq)
    assert r.status_code == 422 and "multiple choice" in r.text
    blank = {"kind": "technical", "qtype": "blank", "prompt": "The command ____ lists files.", "accepted_answers": ["ls"]}
    assert client.post(url, headers=rec, json=blank).status_code == 422
    assert client.post(url, headers=rec, json={**mcq, "kind": "aptitude", "qtype": "coding"}).status_code == 422
    coding = {"kind": "technical", "qtype": "coding", "difficulty": "hard", "prompt": "Write double(n) returning n times two.",
              "function_name": "double", "language": "javascript", "test_cases": [{"args": [2], "expected": 4}, {"args": [5], "expected": 10}],
              "reference_solution": "function double(n){return n*2}"}
    r = client.post(url, headers=rec, json=coding)
    assert r.status_code == 201 and r.json()["marks"] == 15 and r.json()["language"] == "javascript"
    bad = client.post(url, headers=rec, json={**coding, "reference_solution": "function double(n){return n+1}"})
    assert bad.status_code == 422 and "reference solution" in bad.json()["detail"]
    schema = "CREATE TABLE t(a INTEGER); INSERT INTO t VALUES (1),(2);"
    sql = {"kind": "technical", "qtype": "sql", "difficulty": "medium", "prompt": "Return the sum of column a from table t.",
           "sql_schema": schema, "expected_rows": [[3]]}
    assert client.post(url, headers=rec, json=sql).status_code == 201
    assert client.post(url, headers=rec, json={**sql, "sql_schema": "DROP TABLE t;"}).status_code == 422
    assert client.post(url, headers=rec, json={**sql, "sql_schema": "ATTACH DATABASE 'x' AS y;"}).status_code == 422
    apt = {"kind": "aptitude", "qtype": "mcq", "difficulty": "medium", "prompt": "Which number is a prime: 21, 23, 27, 33?",
           "options": ["21", "23", "27", "33"], "correct_index": 1}
    assert client.post(url, headers=rec, json={**apt, "options": ["a", "a"]}).status_code == 422
    ids = [client.post(url, headers=rec, json=apt).json()["id"]]
    listing = client.get(url, headers=rec).json()
    assert len(listing["questions"]) == 3 and listing["summary"]["aptitude"] == 1
    assert listing["summary"]["technical_by_tier"] == {"easy": 0, "medium": 1, "hard": 1}

    # access control
    assert client.get(url, headers=seeker).status_code == 403
    assert client.post(url, headers=seeker, json=apt).status_code == 403
    other = reg(client, "rec77@test.dev", "Rec Seven", role="recruiter", company_name="Seven Labs")
    assert client.get(url, headers=other).status_code == 404
    assert client.delete(f"/questions/{ids[0]}", headers=other).status_code == 404
    assert client.post(url + "/draft", headers=rec, json={"topic": "caching", "kind": "aptitude"}).status_code == 503  # no API key configured
    assert client.post(url + "/draft", headers=rec, json={"topic": "caching", "kind": "technical"}).status_code == 422  # technical is hand-written

    # the candidate gets exactly the recruiter's aptitude paper (1 question), never extra generated ones
    k = reg(client, "cq@test.dev", "Cq Candidate")
    client.post("/users/me/resume", headers=k, files={"file": ("r.docx", make_resume(RESUME_TEXT), DOCX)})
    app_id = client.post("/applications", headers=k, json={"job_id": job["id"]}).json()["id"]
    for stage in ("resume_screening", "aptitude"):
        assert client.patch(f"/applications/{app_id}/status", headers=rec, json={"stage": stage}).status_code == 200
    a = next(x for x in client.get("/assessments", headers=k).json() if x["application_id"] == app_id)
    assert a["ready"] is True
    started = client.post(f"/assessments/{a['assessment_id']}/start", headers=k).json()
    assert [q["prompt"] for q in started["questions"]] == [apt["prompt"]]
    assert all("correct_index" not in q for q in started["questions"])  # answers never leak to the candidate
