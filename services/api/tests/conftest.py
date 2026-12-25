"""Pytest setup: Postgres (Supabase) only, no SQLite fallback.

The schema is built from db/migrations/0001..0003. DDL and seeding run as the admin role;
the application under test (TestClient) connects as the restricted eco_api role so
row-level security applies.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# --- Required database URLs (no fallback) -------------------------------------
_admin_url = (os.environ.get("TEST_DATABASE_ADMIN_URL")
              or os.environ.get("DATABASE_ADMIN_URL"))
_app_url = (os.environ.get("TEST_DATABASE_URL")
            or os.environ.get("DATABASE_URL"))

if not _admin_url:
    raise RuntimeError(
        "DATABASE_ADMIN_URL (or TEST_DATABASE_ADMIN_URL) is required; tests do not fall back to SQLite."
    )
if not _app_url:
    raise RuntimeError(
        "DATABASE_URL (eco_api role, or TEST_DATABASE_URL) is required; tests do not fall back to SQLite."
    )

# The application under test must use the restricted eco_api role.
os.environ["DATABASE_URL"] = _app_url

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
from app.db import SessionLocal, engine  # noqa: E402  (eco_api role)
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.security import SYSTEM_PRINCIPAL  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

# --- Admin engine (DDL + seeding) --------------------------------------------
_admin_engine = create_engine(
    _admin_url,
    connect_args={"sslmode": "require"},
    pool_pre_ping=True,
    future=True,
)
from sqlalchemy.orm import sessionmaker  # noqa: E402
AdminSessionLocal = sessionmaker(bind=_admin_engine, expire_on_commit=False, autoflush=False, future=True)

REPO_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS_DIR = REPO_ROOT / "db" / "migrations"
API_PASSWORD = os.environ.get("API_ROLE_PASSWORD", "")


def _apply_migrations(conn) -> None:
    for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        sql = sql_file.read_text()
        if ":'api_password'" in sql:
            sql = sql.replace(":'api_password'", "'" + API_PASSWORD.replace("'", "''") + "'")
        conn.execute(text(sql))
        conn.commit()


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def fresh_database():
    # Drop every public table as admin (CASCADE handles cross-table policy references).
    with _admin_engine.connect() as _conn:
        _conn.execute(text("""
            DO $$ DECLARE r RECORD; BEGIN
                FOR r IN (SELECT tablename FROM pg_tables WHERE schemaname = 'public') LOOP
                    EXECUTE 'DROP TABLE IF EXISTS public.' || quote_ident(r.tablename) || ' CASCADE';
                END LOOP;
            END $$;
        """))
        _conn.commit()
        # Rebuild the schema from the migrations (not create_all).
        _apply_migrations(_conn)
        _conn.commit()

    # Seed as admin.
    db = AdminSessionLocal()
    try:
        assert seed.seed_demo(db) is True
        db.commit()
    finally:
        db.close()

    notifications.SENT.clear()
    import helpers  # noqa: E402
    helpers.SEEDED = helpers.load_seed_ids()
    yield
