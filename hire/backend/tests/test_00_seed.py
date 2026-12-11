"""Runs first (file name) so other tests have not yet added/removed jobs: checks the seed data."""
from app.config import get_settings

from .conftest import login


def test_seed_accounts_and_data(client):
    for email in ("hr@novacore.dev", "hr@brightpath.dev", "hr@cloudmint.dev", "hr@datavista.dev", "hr@pixelnest.dev", "candidate@hirespark.dev", "admin@hirespark.dev"):
        assert login(client, email)
    h = login(client, "candidate@hirespark.dev")
    jobs, page = [], 1
    while True:  # other tests add newer jobs, so walk every page
        res = client.get(f"/jobs?page_size=50&page={page}", headers=h).json()
        jobs += res["items"]
        if len(jobs) >= res["total"] or not res["items"]:
            break
        page += 1
    seeded = [j for j in jobs if j["company"]["name"] in {"Novacore Technologies", "Brightpath Software", "Cloudmint Systems", "Datavista Analytics", "Pixelnest Digital"}]
    assert len(seeded) >= 25 and all(j["vacancies"] >= 1 and j["interview_mode"] in {"online", "onsite", "both"} for j in seeded)
    assert all(j["apply_start"].startswith("2026-11-19") or j["apply_start"].startswith("2026-11-18") for j in seeded[:25])
    assert all(j["apply_deadline"][:10] in {"2026-12-01", "2026-11-30"} for j in seeded[:25])
    assert client.get("/auth/config").json() == {"google_client_id": get_settings().google_client_id}


