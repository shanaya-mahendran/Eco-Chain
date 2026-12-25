"""FastAPI application entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import config
from .db import SessionLocal, engine
from .models import Base
from .routers import admin, auth, collector, household, kiosk, partner, reports, yard

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("eco.main")


def init_db() -> None:
    if config.is_sqlite:
        # SQLite is the local/test mode. Postgres uses db/migrations.
        Base.metadata.create_all(bind=engine)
    if config.seed_demo:
        from .seed import seed_demo

        db = SessionLocal()
        try:
            created = seed_demo(db)
            if created:
                log.info("DEMO seed data created")
            db.commit()
        finally:
            db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="EcoChain Lanka API",
        version="0.1.0",
        description=(
            "Core engine for EcoChain: identity, matching, verification, points ledger, pricing, "
            "redemption and anonymised recovery reports. FastAPI is the only writer of business data."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for router in (auth.router, household.router, collector.router, yard.router, partner.router,
                   reports.router, admin.router, kiosk.router):
        app.include_router(router, prefix="/api/v1")
    return app


app = create_app()
