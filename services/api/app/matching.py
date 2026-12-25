"""Nearest-first pickup matching: offer, decline, atomic accept, timeout."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from . import notifications
from .audit import audit
from .constants import COLOMBO
from .db import set_context
from .geo import haversine_m
from .models import Collector, Household, PickupRequest
from .points import compute_items
from .security import SYSTEM_PRINCIPAL
from .settings_service import get_settings


class MatchingError(Exception):
    def __init__(self, code: str, status: int = 409):
        super().__init__(code)
        self.code = code
        self.status = status


def _as_system(db):
    prev = db.info.get("principal")
    set_context(db, SYSTEM_PRINCIPAL)
    return prev


def _restore(db, prev) -> None:
    if prev is not None:
        set_context(db, prev)


def _estimated_load_kg(db, request, local_date) -> float:
    try:
        _, _, kg = compute_items(db, request.items, local_date)
        return kg
    except ValueError:
        return 0.0


def _candidates(db, request, household, radius_m: float, s: dict, now: datetime):
    rows = (
        db.execute(
            select(Collector).where(
                Collector.active.is_(True),
                Collector.available.is_(True),
                Collector.lat.is_not(None),
                Collector.lng.is_not(None),
            )
        )
        .scalars()
        .all()
    )
    declined = set(request.declined_collector_ids or [])
    load = _estimated_load_kg(db, request, now.astimezone(COLOMBO).date())
    out = []
    for c in rows:
        if c.id in declined:
            continue
        if s.get("require_same_district", True) and c.district != household.district:
            continue
        if (c.capacity_kg or 0.0) < load:
            continue
        d = haversine_m(request.lat, request.lng, c.lat, c.lng)
        if d > radius_m:
            continue
        out.append((d, c))
    out.sort(key=lambda pair: (pair[0], pair[1].id))
    return out


def offer_next(db, request: PickupRequest, now: datetime | None = None) -> PickupRequest:
    """Offer to the nearest eligible collector. Widen the radius once, else expire."""
    now = now or datetime.now(timezone.utc)
    s = get_settings(db)
    prev = _as_system(db)
    try:
        household = db.get(Household, request.household_id)
        base = float(s["matching_radius_m"])
        factor = float(s["radius_widen_factor"])
        candidates = []
        while True:
            radius = base * (factor ** int(request.widen_level or 0))
            candidates = _candidates(db, request, household, radius, s, now)
            if candidates or int(request.widen_level or 0) >= 1:
                break
            request.widen_level = 1
            db.flush()
        if candidates:
            dist, chosen = candidates[0]
            request.status = "offered"
            request.offered_collector_id = chosen.id
            request.offered_at = now
            request.offer_expires_at = now + timedelta(minutes=float(s["offer_timeout_minutes"]))
            db.flush()
            audit(db, "system", None, "request.offered", "pickup_request", request.id,
                  {"collector_id": chosen.id, "distance_m": round(dist, 1), "radius_m": radius})
            notifications.notify(db, "collector", chosen.id, "New pickup offer",
                                 "A household nearby needs a pickup. Open EcoChain Collector.")
            return request
        request.status = "expired"
        request.expired_at = now
        request.offered_collector_id = None
        request.offered_at = None
        request.offer_expires_at = None
        request.reject_reason = "no_collector_available"
        db.flush()
        audit(db, "system", None, "request.expired", "pickup_request", request.id, {"reason": "no_collector_available"})
        notifications.notify(db, "household", request.household_id, "No collector available",
                             "No collector could take your pickup today. Try again tomorrow.")
        return request
    finally:
        _restore(db, prev)


def _decline_current(db, request: PickupRequest, now: datetime) -> None:
    cid = request.offered_collector_id
    if cid:
        declined = list(request.declined_collector_ids or [])
        if cid not in declined:
            declined.append(cid)
        request.declined_collector_ids = declined
    request.offered_collector_id = None
    request.offer_expires_at = None
    db.flush()
    offer_next(db, request, now)


def accept_offer(db, request_id: str, collector_id: str, now: datetime | None = None) -> PickupRequest:
    """Atomic acceptance: only one collector can win, only while the offer is live."""
    now = now or datetime.now(timezone.utc)
    prev = _as_system(db)
    try:
        req = db.get(PickupRequest, request_id)
        if req is None:
            raise MatchingError("not_found", 404)
        if req.status == "accepted" and req.assigned_collector_id == collector_id:
            return req  # idempotent repeat
        if req.status != "offered" or req.offered_collector_id != collector_id:
            raise MatchingError("offer_not_available", 409)
        if req.offer_expires_at is None or req.offer_expires_at <= now:
            _decline_current(db, req, now)
            raise MatchingError("offer_expired", 409)
        res = db.execute(
            update(PickupRequest)
            .where(
                PickupRequest.id == request_id,
                PickupRequest.status == "offered",
                PickupRequest.offered_collector_id == collector_id,
                PickupRequest.offer_expires_at > now,
            )
            .values(status="accepted", assigned_collector_id=collector_id, accepted_at=now)
        )
        if res.rowcount != 1:
            raise MatchingError("offer_not_available", 409)
        db.flush()
        db.refresh(req)
        audit(db, "collector", collector_id, "offer.accepted", "pickup_request", request_id)
        notifications.notify(db, "household", req.household_id, "Collector accepted",
                             "Your collector is on the way.")
        return req
    finally:
        _restore(db, prev)


def decline_offer(db, request_id: str, collector_id: str, now: datetime | None = None) -> PickupRequest:
    now = now or datetime.now(timezone.utc)
    prev = _as_system(db)
    try:
        req = db.get(PickupRequest, request_id)
        if req is None:
            raise MatchingError("not_found", 404)
        if req.status != "offered" or req.offered_collector_id != collector_id:
            raise MatchingError("offer_not_available", 409)
        audit(db, "collector", collector_id, "offer.declined", "pickup_request", request_id)
        _decline_current(db, req, now)
        return req
    finally:
        _restore(db, prev)


def expire_offers(db, now: datetime | None = None) -> int:
    """Worker task: time out unanswered offers and move them to the next collector."""
    now = now or datetime.now(timezone.utc)
    prev = _as_system(db)
    try:
        rows = (
            db.execute(
                select(PickupRequest).where(PickupRequest.status == "offered", PickupRequest.offer_expires_at <= now)
            )
            .scalars()
            .all()
        )
        for req in rows:
            audit(db, "system", None, "offer.timed_out", "pickup_request", req.id,
                  {"collector_id": req.offered_collector_id})
            _decline_current(db, req, now)
        db.flush()
        return len(rows)
    finally:
        _restore(db, prev)
