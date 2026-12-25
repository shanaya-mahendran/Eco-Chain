"""Database engine, session factory and request-local security context."""
from __future__ import annotations

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from .config import config

_connect_args = {"check_same_thread": False} if config.is_sqlite else {}

engine = create_engine(
    config.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False, future=True)


@event.listens_for(Session, "after_begin")
def _apply_security_context(session: Session, transaction, connection) -> None:  # noqa: ANN001
    """On Postgres, set the RLS context at the start of every transaction.

    On SQLite there is no row-level security; the API scopes every query by actor instead.
    """
    principal = session.info.get("principal")
    if connection.dialect.name == "postgresql" and principal is not None:
        connection.execute(
            text(
                "SELECT set_config('app.user_id', :uid, true), set_config('app.role', :role, true), "
                "set_config('app.staff_id', :sid, true)"
            ),
            {"uid": principal.user_id or "", "role": principal.db_role, "sid": principal.staff_id or ""},
        )


def set_context(session: Session, principal) -> None:  # noqa: ANN001
    """Switch the acting principal for this session (used by system steps and report reads)."""
    session.info["principal"] = principal
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        session.execute(
            text(
                "SELECT set_config('app.user_id', :uid, true), set_config('app.role', :role, true), "
                "set_config('app.staff_id', :sid, true)"
            ),
            {"uid": principal.user_id or "", "role": principal.db_role, "sid": principal.staff_id or ""},
        )
