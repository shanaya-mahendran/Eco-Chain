"""Offline sync, code lifetime, PIN lockout, 24 h limit, sticker visits, fraud holds, ledger."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

import helpers as h
from app.security import SYSTEM_PRINCIPAL
from app import points, security, verification
from app.db import SessionLocal, set_context
from app.models import (
    Collector,
    Household,
    PickupRequest,
    PointsLedger,
    Transaction,
    VerificationCode,
)
from app.schemas import VerificationEventIn


def _make_request_row(db, household_id, collector_id, local_date, status="accepted", items=None, lat=6.9271, lng=79.8612):
    household = db.get(Household, household_id)
    req = PickupRequest(
        household_id=household_id, status=status, local_date=local_date,
        items=items or [{"waste_type_code": "pet_bag", "bag_size": "medium", "bags": 1}],
        lat=lat, lng=lng, area_district=household.district, area_ward=household.ward,
        assigned_collector_id=collector_id, accepted_at=datetime.now(timezone.utc),
    )
    db.add(req)
    db.flush()
    return req


def test_code_lifetime_capture_time_and_sync_gap(client):
    # 1) Captured after the 15-minute lifetime -> rejected, even when synced later.
    s1 = h.service_setup(client, "EC1-DEMO000001", "demo.collector1")
    base = datetime.now(timezone.utc)
    _, res = h.service_code_and_verify(s1, issued_at=base, captured_at=base + timedelta(minutes=16),
                                       verified_at=base + timedelta(minutes=20))
    assert res["status"] == "rejected" and res["reason"] == "code_expired"

    # 2) Captured inside the code lifetime and synced 2 hours later -> credited (capture time rules).
    s2 = h.service_setup(client, "EC1-DEMO000002", "demo.collector2")
    base2 = datetime.now(timezone.utc)
    _, res = h.service_code_and_verify(s2, issued_at=base2, captured_at=base2 + timedelta(seconds=60),
                                       verified_at=base2 + timedelta(hours=2))
    assert res["status"] == "credited" and res["points"] == 50

    # 3) Sync gap larger than 8 hours -> held for review, points stay pending.
    s3 = h.service_setup(client, "EC1-DEMO000003", "demo.collector3")
    base3 = datetime.now(timezone.utc)
    _, res = h.service_code_and_verify(s3, issued_at=base3, captured_at=base3 + timedelta(seconds=60),
                                       verified_at=base3 + timedelta(hours=9))
    assert res["status"] == "held" and "sync_gap" in res["reasons"] and res["points"] == 0
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    assert db.get(PickupRequest, s3["request_id"]).status == "held"
    assert points.balance(db, s3["household_id"]) == 0
    assert db.get(Transaction, res["transaction_id"]).status == "held"
    db.close()

    # 4) Capture time in the future is rejected.
    now = datetime.now(timezone.utc)
    future = VerificationEventIn(**h.qr_event("x.y.z", captured_at=now + timedelta(minutes=30)))
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    collector = db.get(Collector, s1["collector_id"])
    res = verification.verify_event(db, collector, future, now=now)
    assert res["status"] == "rejected" and res["reason"] == "capture_in_future"
    db.close()


def test_pin_is_checked_online_locks_after_five_wrong_tries_and_reissue_works(client):
    hh = h.activate(client, "EC1-DEMO000001")
    h.only_available(client, "demo.collector1")
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    req = h.make_pickup(client, hh["access_token"]).json()
    assert h.accept_offer(client, c1, req["id"]).status_code == 200
    code = h.issue_code(client, hh["access_token"], req["id"]).json()
    wrong = "0001" if code["pin"] != "0001" else "0002"
    results = []
    for _ in range(5):
        results.append(h.verify(client, c1, [h.pin_event(wrong)]).json()["results"][0])
    assert [r["status"] for r in results] == ["rejected"] * 5
    assert [r["reason"] for r in results[:4]] == ["invalid_pin"] * 4
    assert results[4]["reason"] == "pin_locked"
    # Wrong PINs do not consume the code or change the request state.
    detail = client.get(f"/api/v1/household/requests/{req['id']}", headers=h.H(hh["access_token"])).json()
    assert detail["status"] == "code_issued"
    # The correct PIN no longer works: the code is locked.
    locked = h.verify(client, c1, [h.pin_event(code["pin"])]).json()["results"][0]
    assert locked["status"] == "rejected" and locked["reason"] == "pin_locked"
    # A new code from the household works.
    fresh = h.issue_code(client, hh["access_token"], req["id"]).json()
    ok = h.verify(client, c1, [h.pin_event(fresh["pin"])]).json()["results"][0]
    assert ok["status"] == "credited" and ok["points"] == 50 and ok["balance"] == 50
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    first = db.get(VerificationCode, code["code_id"])
    assert first.locked is True and first.attempts == 5 and first.used_at is None
    db.close()
    # Wrong PIN with no active code (after credit) is refused with a clear message.
    none_active = h.verify(client, c1, [h.pin_event(wrong)]).json()["results"][0]
    assert none_active["status"] == "rejected" and none_active["reason"] == "no_active_code"


def test_collector_cannot_verify_same_household_twice_in_24_hours(client):
    setup = h.service_setup(client, "EC1-DEMO000001", "demo.collector1")
    base = datetime.now(timezone.utc).replace(microsecond=0)
    _, first = h.service_code_and_verify(setup, issued_at=base, captured_at=base + timedelta(seconds=30),
                                         verified_at=base + timedelta(seconds=60))
    assert first["status"] == "credited" and first["balance"] == 50

    # Second visit 2 hours later -> refused by the 24-hour rule (judged by capture time).
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    req2 = _make_request_row(db, setup["household_id"], setup["collector_id"], date(2026, 8, 2))
    db.commit()
    setup2 = dict(setup, request_id=req2.id)
    db.close()
    _, second = h.service_code_and_verify(setup2, issued_at=base + timedelta(hours=2),
                                         captured_at=base + timedelta(hours=2, seconds=30),
                                         verified_at=base + timedelta(hours=2, seconds=60))
    assert second["status"] == "rejected" and second["reason"] == "household_24h"
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    assert db.get(PickupRequest, setup2["request_id"]).status == "rejected"
    assert points.balance(db, setup["household_id"]) == 50
    rejected_tx = db.get(Transaction, second["transaction_id"])
    assert rejected_tx.status == "rejected"
    db.close()

    # Third visit 25 hours after the first -> allowed again.
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    req3 = _make_request_row(db, setup["household_id"], setup["collector_id"], date(2026, 8, 4))
    db.commit()
    setup3 = dict(setup, request_id=req3.id)
    db.close()
    _, third = h.service_code_and_verify(setup3, issued_at=base + timedelta(hours=25),
                                         captured_at=base + timedelta(hours=25, seconds=30),
                                         verified_at=base + timedelta(hours=25, seconds=60))
    assert third["status"] == "credited" and third["balance"] == 100


def test_sticker_visit_without_smartphone_proximity_hold_and_review(client):
    hh = h.activate(client, "EC1-DEMO000001")
    h.only_available(client, "demo.collector1")
    c1 = h.collector_login(client, "demo.collector1")["access_token"]

    # A scan far from the registered home is held for review (proximity check, 100 m limit).
    far = h.sticker_event("EC1-DEMO000001", lat=6.9471, lng=79.8612)  # about 2.2 km away
    held = h.verify(client, c1, [far]).json()["results"][0]
    assert held["status"] == "held" and "distance" in held["reasons"] and held["points"] == 0
    bal = client.get("/api/v1/household/points", headers=h.H(hh["access_token"])).json()["balance"]
    assert bal == 0

    # Admin sees the held record and releases it -> points credited.
    admin = h.staff_login(client, "demo.admin")["access_token"]
    queue = client.get("/api/v1/admin/review", headers=h.H(admin)).json()["held"]
    assert len(queue) == 1 and queue[0]["id"] == held["transaction_id"]
    assert queue[0]["fraud_reasons"][0]["rule"] == "distance"
    assert queue[0]["district"] == "Colombo"
    released = client.post(f"/api/v1/admin/review/{held['transaction_id']}",
                           json={"decision": "release", "note": "Checked with collector"}, headers=h.H(admin))
    assert released.status_code == 200 and released.json()["status"] == "credited"
    assert released.json()["household_balance"] == 50
    assert client.get("/api/v1/admin/review", headers=h.H(admin)).json()["held"] == []

    # A second sticker scan by the same collector within 24 h is refused.
    again = h.verify(client, c1, [h.sticker_event("EC1-DEMO000001")]).json()["results"][0]
    assert again["status"] == "rejected" and again["reason"] == "household_24h"

    # A near scan by another collector on the same day for the same household is also within 24 h? No:
    # 24 h is per collector-household pair. Collector2 near the home -> credited (paper bag, 15 pts).
    c2 = h.collector_login(client, "demo.collector2")["access_token"]
    near = h.sticker_event("EC1-DEMO000001", items=[{"waste_type_code": "paper_bag", "bag_size": "medium", "bags": 2}])
    ok = h.verify(client, c2, [near]).json()["results"][0]
    assert ok["status"] == "credited" and ok["points"] == 30
    assert ok["balance"] == 80

    # Unknown or unused sticker -> rejected.
    unknown = h.verify(client, c2, [h.sticker_event("EC1-NOPE00000000")]).json()["results"][0]
    assert unknown["status"] == "rejected" and unknown["reason"] == "unknown_sticker"
    # Sticker scan without items is refused by validation.
    bad = client.post("/api/v1/collector/verifications/sync", json={"events": [{
        "client_event_id": str(uuid.uuid4()), "method": "sticker", "sticker_id": "EC1-DEMO000001",
        "captured_at": datetime.now(timezone.utc).isoformat(), "lat": 6.9271, "lng": 79.8612,
    }]}, headers=h.H(c2))
    assert bad.status_code == 422
    # Revoked sticker cannot be used (admin revokes the activated sticker).
    rev = client.post("/api/v1/admin/stickers/EC1-DEMO000001/revoke", headers=h.H(admin))
    assert rev.status_code == 200
    revoked = h.verify(client, c2, [h.sticker_event("EC1-DEMO000001")]).json()["results"][0]
    assert revoked["status"] == "rejected" and revoked["reason"] == "unknown_sticker"


def test_fraud_rules_hold_unusual_cases_and_admin_can_reject(client):
    admin = h.staff_login(client, "demo.admin")["access_token"]

    # Distance flag on a QR pickup.
    household, c1, req, code, result, event = h.flow_to_credited(client, lat=6.9271, lng=79.8612,
                                                                 event_lat=6.9390, event_lng=79.8612)
    assert result["status"] == "held" and "distance" in result["reasons"]
    detail = client.get(f"/api/v1/household/requests/{req['id']}", headers=h.H(household["access_token"])).json()
    assert detail["status"] == "held"
    assert client.get("/api/v1/household/points", headers=h.H(household["access_token"])).json()["balance"] == 0
    # Reject it: nothing is credited, the request is rejected.
    rejected = client.post(f"/api/v1/admin/review/{result['transaction_id']}",
                           json={"decision": "reject", "note": "Not at the home"}, headers=h.H(admin)).json()
    assert rejected["status"] == "rejected" and rejected["points_awarded"] == 0
    detail = client.get(f"/api/v1/household/requests/{req['id']}", headers=h.H(household["access_token"])).json()
    assert detail["status"] == "rejected"
    # Reviewing the same record again is refused.
    again = client.post(f"/api/v1/admin/review/{result['transaction_id']}", json={"decision": "release"},
                        headers=h.H(admin))
    assert again.status_code == 409

    # Clock drift flag.
    household2, c1b, req2, code2, result2, event2 = h.flow_to_credited(
        client, sticker="EC1-DEMO000002", device_clock_offset_s=3600)
    assert result2["status"] == "held" and "clock_drift" in result2["reasons"]

    # Unusual volume: 20 large bags of PET + 20 large bags of metal = 80 units > 40 (about 320 kg, so use the van).
    household3, c1c, req3, code3, result3, event3 = h.flow_to_credited(client, sticker="EC1-DEMO000003",
                                                                         collector="demo.collector4", items=[
        {"waste_type_code": "pet_bag", "bag_size": "large", "bags": 20},
        {"waste_type_code": "metal_bag", "bag_size": "large", "bags": 20},
    ])
    assert result3["status"] == "held" and "volume" in result3["reasons"]

    # Cancelled while the collector was offline -> held for review, then released -> credited.
    setup4 = h.service_setup(client, "EC1-DEMO000004", "demo.collector1")
    code4 = h.issue_code(client, setup4["household_token"], setup4["request_id"]).json()
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    row = db.get(PickupRequest, setup4["request_id"])
    row.status = "cancelled"
    row.cancelled_at = datetime.now(timezone.utc)
    db.commit()
    db.close()
    closed = h.verify(client, setup4["collector_token"], [h.qr_event(code4["qr_token"], ceid=None)]).json()["results"][0]
    assert closed["status"] == "held" and "request_closed_offline" in closed["reasons"], closed
    released = client.post(f"/api/v1/admin/review/{closed['transaction_id']}",
                           json={"decision": "release"}, headers=h.H(admin)).json()
    assert released["status"] == "credited" and released["points_awarded"] == 50
    assert released["household_balance"] == 50

    # A non-admin cannot review.
    brand = h.staff_login(client, "demo.brand")["access_token"]
    assert client.post(f"/api/v1/admin/review/{result2['transaction_id']}", json={"decision": "release"},
                       headers=h.H(brand)).status_code == 403
    assert client.get("/api/v1/admin/review", headers=h.H(brand)).status_code == 403


def test_offline_batch_sync_is_idempotent_and_reports_pending_until_accepted(client):
    setup = h.service_setup(client, "EC1-DEMO000001", "demo.collector1")
    base = datetime.now(timezone.utc).replace(microsecond=0)
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    req = db.get(PickupRequest, setup["request_id"])
    household = db.get(Household, setup["household_id"])
    collector = db.get(Collector, setup["collector_id"])
    code = verification.issue_code(db, req, household, now=base)
    db.commit()
    event = h.qr_event(code["qr_token"], captured_at=base + timedelta(seconds=20), ceid=str(uuid.uuid4()))
    # The event is stored on the device first: no points before the server accepts it.
    assert points.balance(db, setup["household_id"]) == 0
    events = [VerificationEventIn(**event), VerificationEventIn(**event)]
    batch1 = verification.sync_events(db, collector, events, now=base + timedelta(minutes=5))
    db.commit()
    assert batch1[0]["status"] == "credited" and batch1[0]["duplicate"] is False
    assert batch1[1]["status"] == "credited" and batch1[1]["duplicate"] is True
    assert points.balance(db, setup["household_id"]) == 50
    # Sync again later (reconnect / app open / button): same result, still 50 points.
    batch2 = verification.sync_events(db, collector, [VerificationEventIn(**event)], now=base + timedelta(hours=1))
    db.commit()
    assert batch2[0]["duplicate"] is True and batch2[0]["points"] == 50
    assert points.balance(db, setup["household_id"]) == 50
    ledger = db.execute(select(PointsLedger).where(PointsLedger.household_id == setup["household_id"])).scalars().all()
    assert len(ledger) == 1
    db.close()
    # The same client event ID sent by a different collector is refused.
    c2 = h.collector_login(client, "demo.collector2")["access_token"]
    conflict = h.verify(client, c2, [event]).json()["results"][0]
    assert conflict["status"] == "rejected" and conflict["reason"] == "event_id_conflict"


def test_ledger_is_append_only_and_database_constraints_hold(client):
    household, c1, req, code, result, event = h.flow_to_credited(client)
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    entry = db.execute(select(PointsLedger)).scalars().first()
    entry.points = 9999
    with pytest.raises(ValueError):
        db.flush()
    db.rollback()
    entry = db.execute(select(PointsLedger)).scalars().first()
    db.delete(entry)
    with pytest.raises(ValueError):
        db.flush()
    db.rollback()
    # Balance is always the sum of ledger entries.
    rows = db.execute(select(PointsLedger).where(PointsLedger.household_id == household["household_id"])).scalars().all()
    assert sum(r.points for r in rows) == 50
    # Unique client event ID is enforced by the database.
    existing = db.execute(select(Transaction)).scalars().first()
    db.add(Transaction(household_id=existing.household_id, collector_id=existing.collector_id, method="qr",
                       client_event_id=existing.client_event_id, status="credited",
                       captured_at=datetime.now(timezone.utc)))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    db.close()
    # Session context helper exists for Postgres RLS (no-op on SQLite).
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    db.execute(text("SELECT 1"))
    db.close()
