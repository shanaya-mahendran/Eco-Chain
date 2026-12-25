"""Pytest setup: one temporary SQLite database per session, reset and seeded for every test."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="eco-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db".replace("\\", "/")
os.environ["SEED_DEMO"] = "false"
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-jwt-secret-not-for-production"
os.environ["JWT_TTL_MINUTES"] = "60"
os.environ["REPORT_HASH_SECRET"] = "test-report-hash-secret"
os.environ.pop("QR_PRIVATE_KEY", None)
os.environ.pop("OSRM_URL", None)
os.environ.pop("SUPABASE_URL", None)
os.environ.pop("SUPABASE_JWT_SECRET", None)
os.environ.pop("VAPID_PUBLIC_KEY", None)
os.environ.pop("VAPID_PRIVATE_KEY", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import notifications, seed  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
import helpers  # noqa: E402


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        assert seed.seed_demo(db) is True
        db.commit()
    finally:
        db.close()
    notifications.SENT.clear()
    helpers.SEEDED = helpers.load_seed_ids()
    yield
