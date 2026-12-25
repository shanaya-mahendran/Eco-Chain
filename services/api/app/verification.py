"""Pickup verification: code issuing, PIN checking, server checks, crediting.

Offline sync is safe because the rules use the capture time and every event has a
unique client_event_id: a repeated sync returns the earlier result and never credits twice.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import notifications
from .audit import audit
from .constants import COLOMBO
from .geo import haversine_m
from .models import (
    Collector,
    FraudFlag,
    Household,
    PickupRequest,
    QrSticker,
    Transaction,
    TransactionItem,
    VerificationCode,
    utcnow,
)
from .points import add_entry, balance as points_balance, compute_items
from .security import gen_numeric, hash_secret, sign_qr, verify_qr, verify_secret
from .settings_service import get_settings

MESSAGES = {
    "credited": "Pickup verified. Points are credited.",
    "held": "Pickup saved as held for review.",
    "duplicate": "Already processed.",
    "invalid_qr": "QR code is not valid. Ask the household for a new one.",
    "invalid_pin": "Wrong PIN. Ask the household to read the PIN again.",
    "pin_locked": "Too many wrong PINs. Ask the household for a new code.",
    "no_active_code": "No active code. Ask the household to tap 'Collector is here'.",
    "not_assigned": "This code is for another collector.",
    "code_expired": "Code expired. Ask the household for a new one.",
    "outside_code_lifetime": "Code was not valid at the capture time. Ask the household for a new one.",
    "code_superseded": "This code was replaced. Ask the household for a new one.",
    "code_already_used": "This code was already used.",
    "request_cancelled": "The request was cancelled while you were offline. Saved for review.",
    "household_24h": "You already collected from this household in the last 24 hours.",
    "unknown_sticker": "This sticker is not active. Ask the household to activate it.",
    "household_suspended": "This household is not active.",
    "bad_items": "Check the material and bag count.",
    "capture_in_future": "Capture time is in the future. Check the device clock.",
    "event_id_conflict": "This event ID belongs to another collector.",
    "already_credited": "This pickup is already credited.",
    "already_held": "This pickup is already waiting for review.",
    "request_rejected": "This pickup was rejected. Ask the household to make a new request.",
    "request_closed_offline": "The request closed while you were offline. Saved for review.",
    "request_invalid_state": "This pickup can no longer be verified. Ask the household to make a new request.",
}


class VerificationError(Exception):
    def __init__(self, code: str, status: int = 400, message: str | None = None):
        super().__init__(code)
        self.code = code
        self.status = status
        self.message = message or MESSAGES.get(code, code)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _res(client_event_id: str, status: str, *, reason: str | None = None, reasons: list[str] | None = None,
         points: int = 0, balance: int | None = None, request_id: str | None = None,
         transaction_id: str | None = None, duplicate: bool = False) -> dict:
    return {
        "client_event_id": client_event_id,
        "status": status,
        "duplicate": duplicate,
        "reason": reason,
        "reasons": reasons or [],
        "points": points,
        "balance": balance,
        "request_id": request_id,
        "transaction_id": transaction_id,
        "message": MESSAGES.get("duplicate" if duplicate else (reason or status), status),
    }


def _result_from_tx(db, tx: Transaction, duplicate: bool = True) -> dict:
    return _res(
        tx.client_event_id,
        tx.status,
        reason=tx.reason,
        reasons=[f["rule"] for f in (tx.fraud_reasons or [])],
        points=tx.points_awarded,
        balance=points_balance(db, tx.household_id),
        request_id=tx.request_id,
        transaction_id=tx.id,
        duplicate=duplicate,
    )


# --- code issuing -------------------------------------------------------------

def issue_code(db, request: PickupRequest, household: Household, now: datetime | None = None) -> dict:
    """Issued only when the household taps 'Collector is here'. Valid 15 minutes by default."""
    now = now or utcnow()
    s = get_settings(db)
    if request.household_id != household.id:
        raise VerificationError("not_found", 404, "Request not found.")
    if request.status not in ("accepted", "code_issued"):
        raise VerificationError("request_not_accepted", 409,
                                "A code can be shown only after a collector accepts your pickup.")
    if not request.assigned_collector_id:
        raise VerificationError("request_not_accepted", 409, "No collector is assigned yet.")
    expires = now + timedelta(minutes=float(s["code_ttl_minutes"]))
    previous = (
        db.execute(
            select(VerificationCode).where(
                VerificationCode.request_id == request.id,
                VerificationCode.used_at.is_(None),
                VerificationCode.invalidated_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    for old in previous:
        old.invalidated_at = now
    pin = gen_numeric(4)
    code = VerificationCode(
        request_id=request.id,
        collector_id=request.assigned_collector_id,
        pin_hash=hash_secret(pin),
        issued_at=now,
        expires_at=expires,
    )
    db.add(code)
    db.flush()
    claims = {
        "typ": "pickup",
        "rid": request.id,
        "cid": request.assigned_collector_id,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": code.id,
    }
    token = sign_qr(claims)
    request.status = "code_issued"
    request.code_issued_at = now
    db.flush()
    collector = db.get(Collector, request.assigned_collector_id)
    audit(db, "household", household.id, "code.issued", "pickup_request", request.id,
          {"code_id": code.id, "expires_at": expires.isoformat()})
    return {
        "request_id": request.id,
        "code_id": code.id,
        "pin": pin,
        "qr_token": token,
        "issued_at": now,
        "expires_at": expires,
        "collector_display_name": collector.display_name if collector else None,
        "collector_vehicle": collector.vehicle_type if collector else None,
    }


# --- verification -------------------------------------------------------------

def _record_rejection(db, collector: Collector, household: Household, request, method: str, ceid: str,
                      captured_at: datetime, now: datetime, ev, reason: str, sticker=None, code=None) -> Transaction:
    tx = Transaction(
        request_id=request.id if request is not None else None,
        household_id=household.id,
        collector_id=collector.id,
        method=method,
        client_event_id=ceid,
        status="rejected",
        captured_at=captured_at,
        received_at=now,
        lat=ev.lat,
        lng=ev.lng,
        accuracy_m=ev.accuracy_m,
        sticker_id=sticker.id if sticker is not None else None,
        code_id=code.id if code is not None else None,
        fraud_reasons=[],
        reason=reason,
        points_awarded=0,
    )
    db.add(tx)
    db.flush()
    return tx


def _find_pin_code(db, collector: Collector, pin: str, now: datetime, s: dict) -> tuple[VerificationCode | None, str | None]:
    """Return (code, None) on a PIN match or (None, rejection_reason)."""
    candidates = (
        db.execute(
            select(VerificationCode)
            .where(
                VerificationCode.collector_id == collector.id,
                VerificationCode.expires_at > now,
                VerificationCode.used_at.is_(None),
                VerificationCode.invalidated_at.is_(None),
            )
            .order_by(VerificationCode.issued_at.desc())
        )
        .scalars()
        .all()
    )
    if not candidates:
        return None, "no_active_code"
    for c in candidates:
        if c.locked:
            return None, "pin_locked"
    for c in candidates:
        if verify_secret(pin, c.pin_hash):
            return c, None
    # Wrong PIN: count the attempt on the newest active code; lock after the configured limit.
    newest = candidates[0]
    newest.attempts = int(newest.attempts or 0) + 1
    if newest.attempts >= int(s["pin_max_attempts"]):
        newest.locked = True
        db.flush()
        audit(db, "collector", collector.id, "code.locked", "verification_code", newest.id,
              {"attempts": newest.attempts})
        return None, "pin_locked"
    db.flush()
    return None, "invalid_pin"


def verify_event(db, collector: Collector, ev, now: datetime | None = None) -> dict:
    """Process one verification event. Returns a result dict; never raises for rule failures."""
    now = now or utcnow()
    s = get_settings(db)
    ceid = str(ev.client_event_id)

    # Idempotency: the same event ID returns the earlier result.
    existing = db.execute(select(Transaction).where(Transaction.client_event_id == ceid)).scalars().first()
    if existing is not None:
        if existing.collector_id != collector.id:
            return _res(ceid, "rejected", reason="event_id_conflict")
        return _result_from_tx(db, existing, duplicate=True)

    method = ev.method
    captured_at = _utc(ev.captured_at)
    if captured_at > now + timedelta(minutes=5):
        return _res(ceid, "rejected", reason="capture_in_future")

    code: VerificationCode | None = None
    request: PickupRequest | None = None
    sticker: QrSticker | None = None
    household: Household | None = None
    forced_flags: list[dict] = []

    if method == "qr":
        try:
            claims = verify_qr(ev.qr_token or "", check_expiry=False)
        except ValueError:
            return _res(ceid, "rejected", reason="invalid_qr")
        code = db.get(VerificationCode, str(claims.get("jti")))
        if code is None or code.request_id != claims.get("rid") or code.collector_id != claims.get("cid"):
            return _res(ceid, "rejected", reason="invalid_qr")
        if code.collector_id != collector.id:
            return _res(ceid, "rejected", reason="not_assigned")
        request = db.get(PickupRequest, code.request_id)
        if request is None:
            return _res(ceid, "rejected", reason="invalid_qr")
        household = db.get(Household, request.household_id)
    elif method == "pin":
        pin = ev.pin or ""
        if not (len(pin) == 4 and pin.isdigit()):
            return _res(ceid, "rejected", reason="invalid_pin")
        code, pin_error = _find_pin_code(db, collector, pin, now, s)
        if pin_error or code is None:
            return _res(ceid, "rejected", reason=pin_error or "invalid_pin")
        request = db.get(PickupRequest, code.request_id)
        if request is None:
            return _res(ceid, "rejected", reason="invalid_qr")
        household = db.get(Household, request.household_id)
    else:  # sticker: household without a smartphone
        sticker = (
            db.execute(select(QrSticker).where(QrSticker.code == (ev.sticker_id or "").strip().upper()))
            .scalars()
            .first()
        )
        if sticker is None or sticker.status != "active" or not sticker.household_id:
            return _res(ceid, "rejected", reason="unknown_sticker")
        household = db.get(Household, sticker.household_id)

    if household is None:
        return _res(ceid, "rejected", reason="unknown_sticker")
    if household.status != "active":
        return _res(ceid, "rejected", reason="household_suspended")

    req_result_id = request.id if request is not None else None

    # Request and code state checks (QR and PIN use a request-bound one-time code).
    if request is not None:
        if request.assigned_collector_id != collector.id:
            return _res(ceid, "rejected", reason="not_assigned", request_id=req_result_id)
        st = request.status
        if st in ("credited", "verified"):
            return _res(ceid, "rejected", reason="already_credited", request_id=req_result_id,
                        balance=points_balance(db, household.id))
        if st == "held":
            return _res(ceid, "rejected", reason="already_held", request_id=req_result_id)
        if st == "rejected":
            return _res(ceid, "rejected", reason="request_rejected", request_id=req_result_id)
        if st in ("cancelled", "expired"):
            forced_flags.append({"rule": "request_closed_offline", "detail": {"status": st}})
            request_stays_closed = True
        else:
            request_stays_closed = False
            if st != "code_issued" or code is None:
                return _res(ceid, "rejected", reason="request_invalid_state", request_id=req_result_id)
            if code.invalidated_at is not None:
                return _res(ceid, "rejected", reason="code_superseded", request_id=req_result_id)
            if code.used_at is not None:
                return _res(ceid, "rejected", reason="code_already_used", request_id=req_result_id)
            if captured_at < code.issued_at:
                return _res(ceid, "rejected", reason="outside_code_lifetime", request_id=req_result_id)
            if captured_at > code.expires_at:
                return _res(ceid, "rejected", reason="code_expired", request_id=req_result_id)
    else:
        request_stays_closed = False

    # Rule: a collector cannot verify the same household twice in 24 hours (by capture time).
    window_start = captured_at - timedelta(hours=24)
    window_end = captured_at + timedelta(hours=24)
    prior = (
        db.execute(
            select(Transaction).where(
                Transaction.collector_id == collector.id,
                Transaction.household_id == household.id,
                Transaction.status.in_(("credited", "held")),
                Transaction.captured_at > window_start,
                Transaction.captured_at < window_end,
            )
        )
        .scalars()
        .first()
    )
    if prior is not None:
        tx = _record_rejection(db, collector, household, request, method, ceid, captured_at, now, ev,
                               "collector_household_24h", sticker=sticker, code=code)
        if request is not None and request.status in ("code_issued", "accepted"):
            request.status = "rejected"
            request.reject_reason = "collector_household_24h"
            request.verified_at = captured_at
        db.flush()
        audit(db, "collector", collector.id, "verification.rejected", "transaction", tx.id, {"reason": "household_24h"})
        return _res(ceid, "rejected", reason="household_24h", request_id=req_result_id, transaction_id=tx.id,
                    balance=points_balance(db, household.id))

    # Items: the collector may correct the quantity; sticker pickups always carry items.
    raw_items = ev.items if ev.items is not None else (request.items if request is not None else None)
    if not raw_items:
        return _res(ceid, "rejected", reason="bad_items", request_id=req_result_id)
    local_date = captured_at.astimezone(COLOMBO).date()
    try:
        computed, total_points, total_kg = compute_items(db, raw_items, local_date)
    except ValueError:
        return _res(ceid, "rejected", reason="bad_items", request_id=req_result_id)
    total_units = sum(c["units"] for c in computed)

    # Unusual cases are held for admin review, not credited now.
    reasons: list[dict] = list(forced_flags)
    accuracy = ev.accuracy_m
    if ev.lat is None or ev.lng is None:
        reasons.append({"rule": "location_missing", "detail": {}})
    else:
        if method == "sticker":
            limit = float(s["sticker_max_distance_m"])
        else:
            limit = float(s["verify_max_distance_m"])
        dist = round(haversine_m(ev.lat, ev.lng, household.lat, household.lng), 1)
        if dist > limit:
            reasons.append({"rule": "distance", "detail": {"distance_m": dist, "limit_m": limit}})
    gap_hours = (now - captured_at).total_seconds() / 3600.0
    if gap_hours > float(s["sync_gap_max_hours"]):
        reasons.append({"rule": "sync_gap", "detail": {"gap_hours": round(gap_hours, 2)}})
    if ev.device_clock_offset_s is not None and abs(ev.device_clock_offset_s) > float(s["clock_drift_max_minutes"]) * 60:
        reasons.append({"rule": "clock_drift", "detail": {"offset_s": ev.device_clock_offset_s}})
    if total_units > float(s["volume_max_units"]):
        reasons.append({"rule": "volume", "detail": {"units": total_units}})

    # Impossible travel: faster than the configured speed between two households.
    if ev.lat is not None and ev.lng is not None:
        recent = (
            db.execute(
                select(Transaction)
                .where(
                    Transaction.collector_id == collector.id,
                    Transaction.status.in_(("credited", "held")),
                    Transaction.household_id != household.id,
                    Transaction.captured_at <= captured_at,
                    Transaction.captured_at >= captured_at - timedelta(hours=6),
                    Transaction.lat.is_not(None),
                )
                .order_by(Transaction.captured_at.desc())
            )
            .scalars()
            .all()
        )
        if recent:
            last = recent[0]
            hours = (captured_at - last.captured_at).total_seconds() / 3600.0
            dist_km = haversine_m(ev.lat, ev.lng, last.lat, last.lng) / 1000.0
            if hours <= 0:
                if dist_km > 0.2:
                    reasons.append({"rule": "impossible_travel", "detail": {"km": round(dist_km, 2), "hours": 0}})
            else:
                speed = dist_km / hours
                if speed > float(s["impossible_travel_kmh"]):
                    reasons.append({"rule": "impossible_travel", "detail": {"kmh": round(speed, 1)}})

    # Repeated household and collector pairs inside the window.
    pair_since = captured_at - timedelta(days=int(s["repeated_pair_window_days"]))
    pair_rows = (
        db.execute(
            select(Transaction.id).where(
                Transaction.collector_id == collector.id,
                Transaction.household_id == household.id,
                Transaction.status.in_(("credited", "held")),
                Transaction.captured_at > pair_since,
                Transaction.captured_at < window_end,
            )
        )
        .scalars()
        .all()
    )
    if len(pair_rows) + 1 > int(s["repeated_pair_max"]):
        reasons.append({"rule": "repeated_pair", "detail": {"visits": len(pair_rows) + 1}})

    held = bool(reasons)
    dist_value = None
    if ev.lat is not None and ev.lng is not None:
        dist_value = round(haversine_m(ev.lat, ev.lng, household.lat, household.lng), 1)

    tx = Transaction(
        request_id=req_result_id,
        household_id=household.id,
        collector_id=collector.id,
        method=method,
        client_event_id=ceid,
        status="held" if held else "credited",
        captured_at=captured_at,
        received_at=now,
        lat=ev.lat,
        lng=ev.lng,
        accuracy_m=accuracy,
        distance_m=dist_value,
        sticker_id=sticker.id if sticker is not None else None,
        code_id=code.id if code is not None else None,
        fraud_reasons=reasons,
        points_awarded=0 if held else total_points,
    )
    db.add(tx)
    db.flush()
    for c in computed:
        db.add(
            TransactionItem(
                transaction_id=tx.id,
                waste_type_id=c["waste_type_id"],
                bag_size=c["bag_size"],
                bags=c["bags"],
                units=c["units"],
                estimated_kg=c["estimated_kg"],
                points=c["points"],
            )
        )
    if code is not None:
        code.used_at = now
    if request is not None:
        request.verified_at = captured_at

    if held:
        for r in reasons:
            db.add(FraudFlag(transaction_id=tx.id, household_id=household.id, collector_id=collector.id,
                             rule=r["rule"], detail=r["detail"]))
        if request is not None and not request_stays_closed and request.status in ("code_issued", "accepted"):
            request.status = "held"
        db.flush()
        audit(db, "collector", collector.id, "verification.held", "transaction", tx.id,
              {"rules": [r["rule"] for r in reasons], "distance_m": dist_value})
        notifications.notify(db, "household", household.id, "Pickup under review",
                             "We are checking this pickup. Points arrive after review.")
        return _res(ceid, "held", reason=(reasons[0]["rule"] if reasons else "held"),
                    reasons=[r["rule"] for r in reasons], points=0,
                    balance=points_balance(db, household.id), request_id=req_result_id, transaction_id=tx.id)

    if request is not None:
        request.status = "credited"
        request.completed_at = now
    db.flush()
    add_entry(db, household.id, "credit", total_points, transaction_id=tx.id,
              note=f"Pickup verified ({method})", created_by="system")
    db.flush()
    audit(db, "collector", collector.id, "verification.credited", "transaction", tx.id,
          {"points": total_points, "method": method, "estimated_kg": total_kg})
    notifications.notify(db, "household", household.id, "Points credited",
                         f"You earned {total_points} points.")
    return _res(ceid, "credited", points=total_points, balance=points_balance(db, household.id),
                request_id=req_result_id, transaction_id=tx.id)


def sync_events(db, collector: Collector, events, now: datetime | None = None) -> list[dict]:
    """Process a batch of events. Each event is independent and idempotent.

    Runs under the internal system context: the collector is already authenticated and every
    row written here is tied to that collector id, which is what RLS collector policies would
    check. System context is needed for sticker visits (no request row) and fraud flags.
    """
    from .db import set_context
    from .security import SYSTEM_PRINCIPAL

    now = now or utcnow()
    prev = db.info.get("principal")
    set_context(db, SYSTEM_PRINCIPAL)
    results: list[dict] = []
    try:
        for ev in events:
            ceid = str(ev.client_event_id)
            try:
                with db.begin_nested():
                    res = verify_event(db, collector, ev, now)
                results.append(res)
            except IntegrityError:
                existing = db.execute(select(Transaction).where(Transaction.client_event_id == ceid)).scalars().first()
                if existing is not None:
                    results.append(_result_from_tx(db, existing, duplicate=True))
                else:
                    # Database backstop (24 h exclusion constraint) blocked a concurrent duplicate visit.
                    results.append(_res(ceid, "rejected", reason="household_24h"))
    finally:
        if prev is not None:
            set_context(db, prev)
    return results
