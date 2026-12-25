"""Shared helpers for API tests."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app import verification
from app.db import SessionLocal, set_context
from app.security import SYSTEM_PRINCIPAL
from app.models import Collector, Household, Partner, PickupRequest, ScrapYard
from app.schemas import VerificationEventIn

DEMO_PW = os.environ.get("DEMO_PASSWORD", "demo-pass-2026")
SEEDED: dict = {}


def load_seed_ids() -> dict:
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    try:
        yards = db.execute(select(ScrapYard).order_by(ScrapYard.name)).scalars().all()
        partners = db.execute(select(Partner).order_by(Partner.name)).scalars().all()
        collectors = {c.username: c.id for c in db.execute(select(Collector)).scalars().all()}
        return {
            "yards": {y.name.split("— ")[-1]: y.id for y in yards},
            "yard_list": [(y.id, y.name) for y in yards],
            "partners": {p.name.split("— ")[-1]: p.id for p in partners},
            "partner_list": [(p.id, p.name) for p in partners],
            "collectors": collectors,
        }
    finally:
        db.close()


def H(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def activate(client, sticker="EC1-DEMO000001", lat=6.9271, lng=79.8612, pin="1234", language="en",
             ward="Ward 1") -> dict:
    r = client.post("/api/v1/auth/sticker/activate", json={
        "sticker_id": sticker, "language": language, "lat": lat, "lng": lng, "ward": ward,
        "consent": True, "redemption_pin": pin,
    })
    assert r.status_code == 200, r.text
    return r.json()


def staff_login(client, username: str, password: str = DEMO_PW) -> dict:
    r = client.post("/api/v1/auth/staff/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def collector_login(client, username: str, password: str = DEMO_PW) -> dict:
    r = client.post("/api/v1/auth/collector/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def set_available(client, token: str, available: bool = True, lat=None, lng=None) -> dict:
    body: dict = {"available": available}
    if lat is not None:
        body.update({"lat": lat, "lng": lng})
    r = client.patch("/api/v1/collector/me", json=body, headers=H(token))
    assert r.status_code == 200, r.text
    return r.json()


def make_pickup(client, h_token: str, items=None):
    items = items or [{"waste_type_code": "pet_bag", "bag_size": "medium", "bags": 1}]
    return client.post("/api/v1/household/requests", json={"items": items}, headers=H(h_token))


def accept_offer(client, c_token: str, request_id: str):
    return client.post(f"/api/v1/collector/offers/{request_id}/accept", headers=H(c_token))


def decline_offer(client, c_token: str, request_id: str):
    return client.post(f"/api/v1/collector/offers/{request_id}/decline", headers=H(c_token))


def issue_code(client, h_token: str, request_id: str):
    return client.post(f"/api/v1/household/requests/{request_id}/code", headers=H(h_token))


def verify(client, c_token: str, events: list):
    return client.post("/api/v1/collector/verifications/sync", json={"events": events}, headers=H(c_token))


def qr_event(qr_token: str, captured_at: datetime | None = None, lat=6.9271, lng=79.8612, ceid=None,
             items=None, **extra) -> dict:
    ev = {
        "client_event_id": ceid or str(uuid.uuid4()),
        "method": "qr",
        "qr_token": qr_token,
        "captured_at": (captured_at or datetime.now(timezone.utc)).isoformat(),
        "lat": lat,
        "lng": lng,
        "accuracy_m": 8.0,
    }
    if items is not None:
        ev["items"] = items
    ev.update(extra)
    return ev


def pin_event(pin: str, captured_at: datetime | None = None, lat=6.9271, lng=79.8612, ceid=None, **extra) -> dict:
    ev = {
        "client_event_id": ceid or str(uuid.uuid4()),
        "method": "pin",
        "pin": pin,
        "captured_at": (captured_at or datetime.now(timezone.utc)).isoformat(),
        "lat": lat,
        "lng": lng,
        "accuracy_m": 8.0,
    }
    ev.update(extra)
    return ev


def sticker_event(sticker: str, items=None, captured_at: datetime | None = None, lat=6.9271, lng=79.8612,
                  ceid=None, **extra) -> dict:
    ev = {
        "client_event_id": ceid or str(uuid.uuid4()),
        "method": "sticker",
        "sticker_id": sticker,
        "items": items or [{"waste_type_code": "pet_bag", "bag_size": "medium", "bags": 1}],
        "captured_at": (captured_at or datetime.now(timezone.utc)).isoformat(),
        "lat": lat,
        "lng": lng,
        "accuracy_m": 8.0,
    }
    ev.update(extra)
    return ev


def only_available(client, username: str) -> None:
    """Make the named collector the only available one, so offers are predictable."""
    admin = staff_login(client, "demo.admin")["access_token"]
    rows = client.get("/api/v1/admin/collectors", headers=H(admin)).json()["collectors"]
    for c in rows:
        if c["available"] != (c["username"] == username):
            client.patch(f"/api/v1/admin/collectors/{c['id']}", json={"available": c["username"] == username},
                         headers=H(admin))


def flow_to_credited(client, sticker="EC1-DEMO000001", collector="demo.collector1", items=None,
                     lat=6.9271, lng=79.8612, event_lat=None, event_lng=None, **ev_extra):
    """API-only end-to-end: activate -> request -> accept -> code -> verify."""
    household = activate(client, sticker=sticker, lat=lat, lng=lng)
    collector_token = collector_login(client, collector)["access_token"]
    only_available(client, collector)
    set_available(client, collector_token, True)
    request = make_pickup(client, household["access_token"], items).json()
    accepted = accept_offer(client, collector_token, request["id"])
    assert accepted.status_code == 200, accepted.text
    code = issue_code(client, household["access_token"], request["id"]).json()
    event = qr_event(code["qr_token"], lat=lat if event_lat is None else event_lat,
                     lng=lng if event_lng is None else event_lng, **ev_extra)
    result = verify(client, collector_token, [event]).json()["results"][0]
    return household, collector_token, request, code, result, event


def service_setup(client, sticker: str, collector_username: str, items=None, lat=6.9271, lng=79.8612) -> dict:
    """Activate, set available, create request and accept through the API. Returns ids."""
    household = activate(client, sticker=sticker, lat=lat, lng=lng)
    collector_token = collector_login(client, collector_username)["access_token"]
    only_available(client, collector_username)
    set_available(client, collector_token, True)
    request = make_pickup(client, household["access_token"], items)
    assert request.status_code == 200, request.text
    request = request.json()
    accepted = accept_offer(client, collector_token, request["id"])
    assert accepted.status_code == 200, accepted.text
    me = client.get("/api/v1/collector/me", headers=H(collector_token)).json()
    return {
        "household_id": household["household_id"],
        "household_token": household["access_token"],
        "collector_id": me["id"],
        "collector_token": collector_token,
        "request_id": request["id"],
        "lat": lat,
        "lng": lng,
    }


def service_code_and_verify(setup: dict, issued_at: datetime, captured_at: datetime, verified_at: datetime,
                            lat=None, lng=None, ceid=None, items=None, pin_ok=True) -> tuple[dict, dict]:
    """Issue a code and verify it with explicit server times (service level)."""
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    try:
        req = db.get(PickupRequest, setup["request_id"])
        household = db.get(Household, setup["household_id"])
        collector = db.get(Collector, setup["collector_id"])
        code_info = verification.issue_code(db, req, household, now=issued_at)
        db.flush()
        event = qr_event(code_info["qr_token"], captured_at=captured_at,
                         lat=setup["lat"] if lat is None else lat,
                         lng=setup["lng"] if lng is None else lng, ceid=ceid, items=items)
        result = verification.verify_event(db, collector, VerificationEventIn(**event), now=verified_at)
        db.commit()
        return code_info, result
    finally:
        db.close()
