"""Database engine, session factory and request-local security context."""
from __future__ import annotations

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from .config import config

_connect_args = {"check_same_thread": False} if config.is_sqlite else {"sslmode": "require"}

_engine_kwargs = {
    "connect_args": _connect_args,
    "pool_pre_ping": True,
    "future": True,
}
if not config.is_sqlite:
    # Keep the pool small for the Supabase free plan.
    _engine_kwargs.update({"pool_size": 2, "max_overflow": 2, "pool_timeout": 30})

engine = create_engine(config.database_url, **_engine_kwargs)

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False, future=True)


def _set_pg_context(connection, principal, sticker_code: str = "") -> None:  # noqa: ANN001
    if connection.dialect.name != "postgresql":
        return
    connection.execute(
        text(
            "SELECT set_config('app.user_id', :uid, true), "
            "set_config('app.role', :role, true), "
            "set_config('app.staff_id', :sid, true), "
            "set_config('app.sticker_code', :sc, true)"
        ),
        {
            "uid": (principal.user_id if principal is not None else "") or "",
            "role": (principal.db_role if principal is not None else "") or "",
            "sid": (principal.staff_id if principal is not None else "") or "",
            "sc": sticker_code or "",
        },
    )


@event.listens_for(Session, "after_begin")
def _apply_security_context(session: Session, transaction, connection) -> None:  # noqa: ANN001
    """On Postgres, set the RLS context at the start of every transaction.

    On SQLite there is no row-level security; the API scopes every query by actor instead.
    When there is no principal, clear every context value so a pooled connection cannot
    carry a previous request's identity into this one.
    """
    principal = session.info.get("principal")
    sticker_code = session.info.get("sticker_code", "")
    _set_pg_context(connection, principal, sticker_code)


def set_context(session: Session, principal) -> None:  # noqa: ANN001
    """Switch the acting principal for this session (used by system steps and report reads)."""
    session.info["principal"] = principal
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        _set_pg_context(session.connection(), principal, session.info.get("sticker_code", ""))


def set_sticker_code(session: Session, code: str) -> None:
    """Record which sticker a public-flow request is presenting.

    Stored on the session and pushed to Postgres as a transaction-local value so the RLS
    policies can restrict public access to that one sticker's household.
    """
    session.info["sticker_code"] = (code or "").strip().upper()
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        _set_pg_context(session.connection(), session.info.get("principal"), session.info["sticker_code"])