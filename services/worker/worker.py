#!/usr/bin/env python
"""EcoChain background worker.

Runs offer timeouts, code expiry, voucher expiry and Web Push delivery on an interval.
Usage: python services/worker/worker.py [--once]
"""
from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "api"))

from app import worker_tasks  # noqa: E402
from app.config import config  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.security import SYSTEM_PRINCIPAL  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s worker %(levelname)s %(message)s")
log = logging.getLogger("eco.worker")


def run_cycle() -> dict:
    db = SessionLocal()
    try:
        # The worker is an internal system actor. On Postgres this sets the RLS context.
        db.info["principal"] = SYSTEM_PRINCIPAL
        return worker_tasks.run_once(db)
    finally:
        db.close()


def main() -> None:
    interval = float(os.environ.get("WORKER_INTERVAL_SECONDS", "15") or "15")
    once = "--once" in sys.argv
    if config.is_sqlite:
        from app.models import Base

        Base.metadata.create_all(bind=engine)
    log.info("started (interval=%ss, database=%s)", interval, "sqlite" if config.is_sqlite else "postgres")
    while True:
        try:
            log.info("cycle %s", run_cycle())
        except Exception as exc:  # noqa: BLE001
            log.exception("worker cycle failed: %s", exc)
        if once:
            break
        time.sleep(interval)


if __name__ == "__main__":
    main()
