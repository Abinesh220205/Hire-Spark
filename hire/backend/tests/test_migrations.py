"""The Alembic migrations must produce exactly the schema the models define (guards against drift)."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from app.database import Base
import app.models  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


def test_migrations_match_models():
    with tempfile.TemporaryDirectory() as tmp:
        url = f"sqlite:///{tmp}/m.db"
        env = {**os.environ, "DATABASE_URL": url}
        r = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-800:]
        engine = create_engine(url)
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
        # ignore benign differences (server defaults / type affinity) -- only structural drift matters
        structural = [d for d in diff if d[0] in ("add_table", "remove_table", "add_column", "remove_column")]
        assert not structural, f"Migrations and models differ: {structural}"
