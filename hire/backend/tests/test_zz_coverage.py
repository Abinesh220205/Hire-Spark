"""Runs last: every API operation must have been exercised by at least one authenticated, non-401 call."""
import re

from app.main import app

from .conftest import HITS

# WebSocket upgrade routes are covered by test_extended's websocket tests, not plain HTTP calls.
SKIP = {("GET", "/health")}


def test_every_operation_is_functionally_exercised(client):
    ok = [(m, p) for m, p, st in HITS if st != 401]
    missing = []
    for path, ops in app.openapi()["paths"].items():
        rx = re.compile("^" + re.sub(r"\{[^}]+\}", r"[^/]+", path) + "$")
        for method in ops:
            m = method.upper()
            if (m, path) in SKIP:
                continue
            if not any(hm == m and rx.match(hp) for hm, hp in ok):
                missing.append(f"{m} {path}")
    assert not missing, "Operations never called with a non-401 result:\n" + "\n".join(missing)
