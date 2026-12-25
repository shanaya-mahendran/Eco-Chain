"""Core loop: activation, request, matching, code, verification, points."""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

import helpers as h
from app.security import SYSTEM_PRINCIPAL
from app import matching, models, points, security, verification
from app.constants import COLOMBO, DAY_BLOCKING_STATES
from app.db import SessionLocal, set_context
from app.models import Collector, Household, PickupRequest, PointsLedger, QrSticker, Transaction, VerificationCode
from app.schemas import VerificationEventIn


def test_activation_has_no_pii_and_issues_short_lived_secret(client):
    # Extra personal fields are rejected outright.
    r = client.post("/api/v1/auth/sticker/activate", json={
        "sticker_id": "EC1-DEMO000001", "language": "en", "lat": 6.9271, "lng": 79.8612, "consent": True,
        "redemption_pin": "1234", "name": "Nimal", "phone": "0770000000",
    })
    assert r.status_code == 422
    # Consent is required.
    r = client.post("/api/v1/auth/sticker/activate", json={
        "sticker_id": "EC1-DEMO000001", "language": "en", "lat": 6.9271, "lng": 79.8612, "consent": False,
        "redemption_pin": "1234",
    })
    assert r.status_code == 422
    # The households table has no name, phone or email column.
    cols = {c.name for c in models.Household.__table__.columns}
    for forbidden in ("name", "phone", "mobile", "email", "phone_number", "whatsapp"):
        assert forbidden not in cols
    # Sticker QR holds a random ID only.
    generated = security.gen_sticker_code()
    assert re.fullmatch(r"EC1-[A-Z2-9]{12}", generated)
    # Activation gives a secret; the stored value is a hash.
    out = h.activate(client, "EC1-DEMO000001")
    assert len(out["recovery_code"]) >= 12
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    household = db.get(Household, out["household_id"])
    assert out["recovery_code"] not in household.recovery_code_hash
    assert household.redemption_pin_hash != "1234"
    assert household.district == "Colombo"
    db.close()
    # The token is short lived (expires_at within JWT_TTL_MINUTES).
    exp = datetime.fromisoformat(out["expires_at"])
    assert timedelta(minutes=55) < exp - datetime.now(timezone.utc) <= timedelta(minutes=61)
    # Restore with sticker ID + recovery code; wrong code fails.
    r = client.post("/api/v1/auth/household/login", json={"sticker_id": "EC1-DEMO000001", "recovery_code": "WRONG-CODE"})
    assert r.status_code == 401
    r = client.post("/api/v1/auth/household/login", json={"sticker_id": "EC1-DEMO000001", "recovery_code": out["recovery_code"]})
    assert r.status_code == 200 and r.json()["household_id"] == out["household_id"]
    # An already used sticker cannot be activated again.
    r = client.post("/api/v1/auth/sticker/activate", json={
        "sticker_id": "EC1-DEMO000001", "language": "en", "lat": 6.9271, "lng": 79.8612, "consent": True,
        "redemption_pin": "1234",
    })
    assert r.status_code == 409


def test_expired_token_is_rejected(client):
    out = h.activate(client, "EC1-DEMO000002")
    expired, _ = security.create_token(out["household_id"], "household", ttl_minutes=-1)
    r = client.get("/api/v1/household/me", headers=h.H(expired))
    assert r.status_code == 401


def test_roles_are_separate_and_households_only_see_their_own_data(client):
    a = h.activate(client, "EC1-DEMO000001")
    b = h.activate(client, "EC1-DEMO000002", lat=6.9290, lng=79.8620)
    c_tok = h.collector_login(client, "demo.collector1")["access_token"]
    yard_tok = h.staff_login(client, "demo.yard1")["access_token"]
    admin_tok = h.staff_login(client, "demo.admin")["access_token"]

    req_a = h.make_pickup(client, a["access_token"]).json()

    # Household A cannot read household B's data or request.
    assert client.get("/api/v1/household/requests", headers=h.H(a["access_token"])).json()["requests"][0]["id"] == req_a["id"]
    assert client.get("/api/v1/household/requests", headers=h.H(b["access_token"])).json()["requests"] == []
    assert client.get(f"/api/v1/household/requests/{req_a['id']}", headers=h.H(b["access_token"])).status_code == 404
    assert client.post(f"/api/v1/household/requests/{req_a['id']}/code", headers=h.H(b["access_token"])).status_code == 404
    assert client.get("/api/v1/household/points", headers=h.H(b["access_token"])).json()["balance"] == 0

    # Cross-role access is refused.
    assert client.get("/api/v1/admin/overview", headers=h.H(a["access_token"])).status_code == 403
    assert client.get("/api/v1/collector/offers", headers=h.H(a["access_token"])).status_code == 403
    assert client.get("/api/v1/household/me", headers=h.H(c_tok)).status_code == 403
    assert client.get("/api/v1/household/me", headers=h.H(yard_tok)).status_code == 403
    assert client.get("/api/v1/admin/overview", headers=h.H(yard_tok)).status_code == 403
    assert client.get("/api/v1/yard/sales", headers=h.H(c_tok)).status_code == 403
    assert client.get("/api/v1/admin/overview", headers=h.H(c_tok)).status_code == 403
    assert client.get("/api/v1/collector/me", headers=h.H(admin_tok)).status_code == 403
    assert client.get("/api/v1/household/requests", headers={}).status_code == 401

    # A collector cannot accept an offer made to another collector.
    other_tok = h.collector_login(client, "demo.collector2")["access_token"]
    assert h.accept_offer(client, other_tok, req_a["id"]).status_code == 409
    # Collector B does not see collector A's offer.
    assert client.get("/api/v1/collector/offers", headers=h.H(other_tok)).json()["offers"] == []


def test_one_open_or_completed_request_per_household_per_day_colombo(client):
    out = h.activate(client, "EC1-DEMO000001")
    first = h.make_pickup(client, out["access_token"])
    assert first.status_code == 200, first.text
    assert first.json()["local_date"] == datetime.now(timezone.utc).astimezone(COLOMBO).date().isoformat()
    second = h.make_pickup(client, out["access_token"])
    assert second.status_code == 409
    # After a cancellation a new request is allowed the same day.
    cancelled = client.post(f"/api/v1/household/requests/{first.json()['id']}/cancel", headers=h.H(out["access_token"]))
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    third = h.make_pickup(client, out["access_token"])
    assert third.status_code == 200
    # The database enforces the same rule with a partial unique index.
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    db.add(PickupRequest(household_id=out["household_id"], status="requested", local_date=date.today(),
                         items=[], lat=6.9, lng=79.9))
    try:
        db.commit()
        raise AssertionError("unique index should have blocked the second request")
    except Exception:
        db.rollback()
    finally:
        db.close()
    # A credited request also blocks the rest of the day.
    credited_day = date(2026, 6, 1)
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    household = db.get(Household, out["household_id"])
    db.add(PickupRequest(household_id=household.id, status="credited", local_date=credited_day, items=[],
                         lat=household.lat, lng=household.lng))
    db.commit()
    db.add(PickupRequest(household_id=household.id, status="requested", local_date=credited_day, items=[],
                         lat=household.lat, lng=household.lng))
    try:
        db.commit()
        raise AssertionError("unique index should have blocked a second request on a credited day")
    except Exception:
        db.rollback()
    finally:
        db.close()


def test_matching_offers_nearest_first_and_moves_on_decline_or_timeout(client):
    # Only collectors 1..3 are available from seed; collector 4 is off.
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    c2 = h.collector_login(client, "demo.collector2")["access_token"]
    c3 = h.collector_login(client, "demo.collector3")["access_token"]
    out = h.activate(client, "EC1-DEMO000001")  # 6.9271, 79.8612
    req = h.make_pickup(client, out["access_token"]).json()
    assert req["status"] == "offered"

    offers = lambda tok: [o["request_id"] for o in client.get("/api/v1/collector/offers", headers=h.H(tok)).json()["offers"]]
    # Nearest is collector1 (about 430 m); the offer shows the area only, not the home location.
    assert offers(c1) == [req["id"]]
    assert offers(c2) == [] and offers(c3) == []
    offer = client.get("/api/v1/collector/offers", headers=h.H(c1)).json()["offers"][0]
    assert offer["area"]["district"] == "Colombo"
    assert "lat" not in offer and "lng" not in offer
    assert offer["items"][0]["waste_type_code"] == "pet_bag"

    # Collector1 declines -> next nearest (collector3, about 2.1 km).
    r = h.decline_offer(client, c1, req["id"])
    assert r.status_code == 200
    assert offers(c1) == [] and offers(c3) == [req["id"]] and offers(c2) == []
    # Collector3 times out -> next nearest (collector2).
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    row = db.get(PickupRequest, req["id"])
    row.offer_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    moved = matching.expire_offers(db, datetime.now(timezone.utc))
    db.commit()
    db.close()
    assert moved == 1
    assert offers(c3) == [] and offers(c2) == [req["id"]]
    # Collector2 declines -> nobody left -> request expires.
    assert h.decline_offer(client, c2, req["id"]).status_code == 200
    final = client.get(f"/api/v1/household/requests/{req['id']}", headers=h.H(out["access_token"])).json()
    assert final["status"] == "expired"
    assert final["reject_reason"] == "no_collector_available"
    # No offers remain anywhere.
    assert offers(c1) == offers(c2) == offers(c3) == []


def test_matching_respects_radius_widening_capacity_and_availability(client):
    admin = h.staff_login(client, "demo.admin")["access_token"]
    # Radius 500 m, widened x2 once -> 1000 m. Turn off other collectors to isolate.
    r = client.patch("/api/v1/admin/settings", json={"values": {"matching_radius_m": 500, "radius_widen_factor": 2}},
                     headers=h.H(admin))
    assert r.status_code == 200, r.text
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    c2 = h.collector_login(client, "demo.collector2")["access_token"]
    c3 = h.collector_login(client, "demo.collector3")["access_token"]
    h.set_available(client, c2, False)
    h.set_available(client, c3, False)
    # Household at 6.9271, 79.8680 is about 430 m from collector1 -> within 500 m.
    out = h.activate(client, "EC1-DEMO000001", lat=6.9271, lng=79.8680)
    req = h.make_pickup(client, out["access_token"]).json()
    assert req["status"] == "offered"
    assert client.get("/api/v1/collector/offers", headers=h.H(c1)).json()["offers"][0]["request_id"] == req["id"]

    # Second household is about 700 m from collector1 (beyond 500 m, within widened 1000 m).
    out2 = h.activate(client, "EC1-DEMO000002", lat=6.9270, lng=79.8715)
    c1_id = h.SEEDED["collectors"]["demo.collector1"]
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    collector = db.get(Collector, c1_id)
    collector.lat, collector.lng = 6.9270, 79.8625  # now about 990 m from household2, beyond 500 m
    db.commit()
    db.close()
    # Make collector1 unavailable for the 2nd household, then check the widened attempt expires for nobody.
    h.set_available(client, c1, False)
    req2 = h.make_pickup(client, out2["access_token"]).json()
    assert req2["status"] == "expired"  # no collector within 1000 m while collector1 is unavailable

    # Availability: collector1 comes back online; a new household (new day via direct insert) is matched.
    h.set_available(client, c1, True)

    # Capacity: a collector who cannot carry the load is skipped.
    created = client.post("/api/v1/admin/collectors", json={
        "username": "tiny.bike", "password": "tiny-bike-pass", "display_name": "DEMO Tiny Bike",
        "vehicle_type": "bike", "capacity_kg": 5, "district": "Colombo", "lat": 6.9270, "lng": 79.8612,
    }, headers=h.H(admin))
    assert created.status_code == 200, created.text
    tiny = h.collector_login(client, "tiny.bike", "tiny-bike-pass")["access_token"]
    h.set_available(client, tiny, True)
    # metal bag large = 2 units x 5 kg = 10 kg > 5 kg capacity; collector1 (60 kg) is available again.
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    collector = db.get(Collector, c1_id)
    collector.lat, collector.lng = 6.9270, 79.8650
    db.commit()
    db.close()
    out3 = h.activate(client, "EC1-DEMO000003", lat=6.9271, lng=79.8612)
    # Bypass the daily rule with a fresh local date by creating the request through the service.
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    req3 = PickupRequest(household_id=out3["household_id"], status="requested", local_date=date(2026, 7, 1),
                         items=[{"waste_type_code": "metal_bag", "bag_size": "large", "bags": 1}],
                         lat=6.9271, lng=79.8612, area_district="Colombo", area_ward="Ward 1")
    db.add(req3)
    db.flush()
    matching.offer_next(db, req3, datetime(2026, 7, 1, 4, 0, tzinfo=timezone.utc))
    db.commit()
    assert req3.offered_collector_id == c1_id  # tiny.bike is nearest but too small
    db.close()


def test_acceptance_is_atomic_and_single_winner(client):
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    c2 = h.collector_login(client, "demo.collector2")["access_token"]
    out = h.activate(client, "EC1-DEMO000001")
    req = h.make_pickup(client, out["access_token"]).json()
    # Wrong collector is refused.
    assert h.accept_offer(client, c2, req["id"]).status_code == 409
    # Winner accepts.
    ok = h.accept_offer(client, c1, req["id"])
    assert ok.status_code == 200 and ok.json()["status"] == "accepted"
    assert ok.json()["request"]["lat"] == 6.9271  # exact location only after acceptance
    # Repeating the same accept is idempotent; another collector can never take it.
    assert h.accept_offer(client, c1, req["id"]).status_code == 200
    assert h.accept_offer(client, c2, req["id"]).status_code == 409
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    row = db.get(PickupRequest, req["id"])
    assert row.assigned_collector_id == h.SEEDED["collectors"]["demo.collector1"]
    db.close()
    # Atomic update: a second session with a stale offer loses the race.
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    req2 = h.make_pickup(client, h.activate(client, "EC1-DEMO000002")["access_token"]).json()
    stale = db.get(PickupRequest, req2["id"])
    assert h.accept_offer(client, c1, req2["id"]).status_code == 200
    from sqlalchemy import update as sa_update

    res = db.execute(
        sa_update(PickupRequest)
        .where(PickupRequest.id == req2["id"], PickupRequest.status == "offered",
               PickupRequest.offered_collector_id == h.SEEDED["collectors"]["demo.collector1"])
        .values(status="accepted", assigned_collector_id=h.SEEDED["collectors"]["demo.collector1"])
    )
    assert res.rowcount == 0
    assert stale is not None
    db.rollback()
    db.close()


def test_accept_after_offer_timeout_reoffers_and_returns_409(client):
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    c3 = h.collector_login(client, "demo.collector3")["access_token"]
    out = h.activate(client, "EC1-DEMO000001")
    req = h.make_pickup(client, out["access_token"]).json()
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    row = db.get(PickupRequest, req["id"])
    row.offer_expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db.commit()
    db.close()
    late = h.accept_offer(client, c1, req["id"])
    assert late.status_code == 409 and late.json()["detail"] == "offer_expired"
    # The request moved to the next collector.
    assert client.get("/api/v1/collector/offers", headers=h.H(c3)).json()["offers"][0]["request_id"] == req["id"]


def test_code_issue_rules_pin_hash_and_signed_qr_claims(client):
    hh = h.activate(client, "EC1-DEMO000001")
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    req = h.make_pickup(client, hh["access_token"]).json()
    # No code before a collector accepts.
    early = h.issue_code(client, hh["access_token"], req["id"])
    assert early.status_code == 409
    assert h.accept_offer(client, c1, req["id"]).status_code == 200
    issued = h.issue_code(client, hh["access_token"], req["id"])
    assert issued.status_code == 200, issued.text
    code = issued.json()
    assert re.fullmatch(r"\d{4}", code["pin"])
    # QR claims: request, collector, issued, expiry, signed with the server key.
    claims = security.verify_qr(code["qr_token"])
    assert claims["typ"] == "pickup"
    assert claims["rid"] == req["id"]
    assert claims["cid"] == h.SEEDED["collectors"]["demo.collector1"]
    assert claims["exp"] - claims["iat"] == 15 * 60
    jwk = client.get("/api/v1/keys/qr").json()
    assert jwk["kty"] == "EC" and jwk["crv"] == "P-256" and jwk["alg"] == "ES256"
    # A tampered token fails signature verification.
    tampered = code["qr_token"][:-4] + ("AAAA" if not code["qr_token"].endswith("AAAA") else "BBBB")
    try:
        security.verify_qr(tampered)
        raise AssertionError("tampered token accepted")
    except ValueError:
        pass
    # The PIN is stored hashed, never in plain text.
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    row = db.get(VerificationCode, code["code_id"])
    assert row.pin_hash != code["pin"] and code["pin"] not in row.pin_hash
    assert row.pin_hash.startswith("pbkdf2_sha256$")
    assert db.get(PickupRequest, req["id"]).status == "code_issued"
    db.close()
    # Re-issuing replaces the old code.
    second = h.issue_code(client, hh["access_token"], req["id"]).json()
    assert second["code_id"] != code["code_id"] and second["pin"] != code["pin"] or second["qr_token"] != code["qr_token"]
    stale = h.verify(client, c1, [h.qr_event(code["qr_token"])]).json()["results"][0]
    assert stale["status"] == "rejected" and stale["reason"] == "code_superseded"
    fresh = h.verify(client, c1, [h.qr_event(second["qr_token"])]).json()["results"][0]
    assert fresh["status"] == "credited" and fresh["points"] == 50


def test_end_to_end_request_to_credited_points_once(client):
    household, c1, req, code, result, event = h.flow_to_credited(client)
    # PET bag, medium, 1 bag -> 50 points.
    assert result["status"] == "credited"
    assert result["points"] == 50
    assert result["balance"] == 50
    # Household sees the credited request and the points ledger.
    detail = client.get(f"/api/v1/household/requests/{req['id']}", headers=h.H(household["access_token"])).json()
    assert detail["status"] == "credited"
    assert detail["points_awarded"] == 50
    points_out = client.get("/api/v1/household/points", headers=h.H(household["access_token"])).json()
    assert points_out["balance"] == 50
    assert [e["entry_type"] for e in points_out["entries"]] == ["credit"]
    # Collector tally.
    me = client.get("/api/v1/collector/me", headers=h.H(c1)).json()
    assert me["tally"]["credited_pickups"] == 1 and me["tally"]["points_credited"] == 50
    # Replaying the same event returns the earlier result and credits nothing new.
    replay = h.verify(client, c1, [event]).json()["results"][0]
    assert replay["duplicate"] is True and replay["status"] == "credited" and replay["points"] == 50
    # A different event with the same QR code is refused (single use).
    second = h.verify(client, c1, [h.qr_event(code["qr_token"])]).json()["results"][0]
    assert second["status"] == "rejected" and second["reason"] == "already_credited"
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    ledger = db.execute(select(PointsLedger).where(PointsLedger.household_id == household["household_id"])).scalars().all()
    assert len(ledger) == 1 and ledger[0].points == 50
    txs = db.execute(select(Transaction).where(Transaction.household_id == household["household_id"],
                                               Transaction.status == "credited")).scalars().all()
    assert len(txs) == 1
    db.close()


def test_points_formula_bag_sizes_and_effective_dated_rates(client):
    # large = x2 units, small = x0.5 units. metal large 1 bag = 2 x 60 = 120; pet small 2 bags = 1 x 50 = 50.
    household, c1, req, code, result, event = h.flow_to_credited(client, items=[
        {"waste_type_code": "metal_bag", "bag_size": "large", "bags": 1},
        {"waste_type_code": "pet_bag", "bag_size": "small", "bags": 2},
    ])
    assert result["status"] == "credited" and result["points"] == 170
    # Every rate from the specification.
    expected = {"pet_bag": 50, "hdpe_bag": 40, "rigid_bag": 30, "mixed_bag": 20, "glass_bag": 25, "metal_bag": 60, "paper_bag": 15}
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    today = date(2026, 2, 1)
    for code_name, rate in expected.items():
        assert points.get_rate(db, code_name, today).points_per_unit == rate
    # E-waste is not a material.
    try:
        points.compute_items(db, [{"waste_type_code": "e_waste", "bag_size": "medium", "bags": 1}], today)
        raise AssertionError("e-waste should not exist")
    except ValueError:
        pass
    db.close()
    # A rate change takes effect from its start date and never alters past records.
    admin = h.staff_login(client, "demo.admin")["access_token"]
    r = client.post("/api/v1/admin/waste-types/rates", json={
        "waste_type_code": "pet_bag", "points_per_unit": 80, "effective_from": "2026-03-01",
    }, headers=h.H(admin))
    assert r.status_code == 200, r.text
    assert r.json()["previous_effective_to"] == "2026-02-28"
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    assert points.get_rate(db, "pet_bag", date(2026, 2, 28)).points_per_unit == 50
    assert points.get_rate(db, "pet_bag", date(2026, 3, 1)).points_per_unit == 80
    _, old_points, _ = points.compute_items(db, [{"waste_type_code": "pet_bag", "bag_size": "medium", "bags": 1}], date(2026, 2, 1))
    _, new_points, _ = points.compute_items(db, [{"waste_type_code": "pet_bag", "bag_size": "medium", "bags": 1}], date(2026, 3, 1))
    assert old_points == 50 and new_points == 80
    db.close()
    # The earlier credited transaction keeps its 170 points.
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    assert points.balance(db, household["household_id"]) == 170
    db.close()


def test_invalid_material_or_quantity_is_rejected(client):
    out = h.activate(client, "EC1-DEMO000001")
    bad_material = h.make_pickup(client, out["access_token"], [{"waste_type_code": "e_waste", "bag_size": "medium", "bags": 1}])
    assert bad_material.status_code == 422
    bad_bags = h.make_pickup(client, out["access_token"], [{"waste_type_code": "pet_bag", "bag_size": "medium", "bags": 0}])
    assert bad_bags.status_code == 422
    big_bags = h.make_pickup(client, out["access_token"], [{"waste_type_code": "pet_bag", "bag_size": "medium", "bags": 21}])
    assert big_bags.status_code == 422
    bad_size = h.make_pickup(client, out["access_token"], [{"waste_type_code": "pet_bag", "bag_size": "huge", "bags": 1}])
    assert bad_size.status_code == 422
