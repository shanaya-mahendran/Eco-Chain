"""Background jobs run by services/worker: offer timeouts, code expiry, voucher expiry, Web Push."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update

from . import matching, notifications, vouchers
from .models import PushSubscription, VerificationCode, utcnow


def expire_codes(db, now: datetime | None = None) -> int:
    now = now or utcnow()
    res = db.execute(
        update(VerificationCode)
        .where(VerificationCode.expires_at <= now, VerificationCode.used_at.is_(None),
               VerificationCode.invalidated_at.is_(None))
        .values(invalidated_at=now)
    )
    return int(res.rowcount or 0)


def deliver_pending_push(db) -> dict:
    """Send a Web Push nudge to subscribed devices. Not sent when keys or library are missing."""
    subs = db.execute(select(PushSubscription)).scalars().all()
    sent = 0
    for sub in subs:
        if notifications.deliver_web_push(sub, {"title": "EcoChain", "body": "You have an update. Open the app."}):
            sent += 1
    return {"subscriptions": len(subs), "sent": sent}


def run_once(db, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    counts = {
        "offers_timed_out": matching.expire_offers(db, now),
        "codes_expired": expire_codes(db, now),
        "vouchers_expired": vouchers.expire_vouchers(db, now),
    }
    counts["push"] = deliver_pending_push(db)
    db.commit()
    return counts
