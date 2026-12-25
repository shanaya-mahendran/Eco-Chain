"""Market, routing, redemption, reports, admin and seed data."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

import pytest

import helpers as h
from app.security import SYSTEM_PRINCIPAL
from app import models, routing, vouchers
from app.config import config
from app.db import SessionLocal, set_context
from app.models import PointsLedger, Voucher
from app.seed import DEMO_PASSWORD, seed_demo


# --- market -------------------------------------------------------------------

def test_yard_prices_publish_and_large_change_confirmation(client):
    yard1 = h.staff_login(client, "demo.yard1")["access_token"]
    current = client.get("/api/v1/yard/prices", headers=h.H(yard1)).json()
    pet = next(row for row in current["prices"] if row["waste_type_code"] == "pet_bag")
    assert pet["price_per_kg"] == 55.0 and pet["is_today"] is True
    # Small change (55 -> 60, about 9%) publishes directly.
    r = client.post("/api/v1/yard/prices/publish", json={"prices": [{"waste_type_code": "pet_bag", "price_per_kg": 60}]},
                    headers=h.H(yard1))
    assert r.status_code == 200, r.text
    assert r.json()["published"][0]["price_per_kg"] == 60.0
    # Large change (60 -> 100, 66%) asks for confirmation first.
    big = client.post("/api/v1/yard/prices/publish", json={"prices": [{"waste_type_code": "pet_bag", "price_per_kg": 100}]},
                      headers=h.H(yard1))
    assert big.status_code == 409
    detail = big.json()["detail"]
    assert detail["code"] == "confirm_required" and detail["confirm"][0]["material"] == "pet_bag"
    # Price is unchanged until confirmed.
    pet_now = next(row for row in client.get("/api/v1/yard/prices", headers=h.H(yard1)).json()["prices"]
                   if row["waste_type_code"] == "pet_bag")
    assert pet_now["price_per_kg"] == 60.0
    confirmed = client.post("/api/v1/yard/prices/publish",
                            json={"prices": [{"waste_type_code": "pet_bag", "price_per_kg": 100}], "confirm": True},
                            headers=h.H(yard1))
    assert confirmed.status_code == 200 and confirmed.json()["confirmed_large_change"] is True
    # A yard cannot publish a material it does not accept (Wellampitiya does not take glass).
    yard2 = h.staff_login(client, "demo.yard2")["access_token"]
    bad = client.post("/api/v1/yard/prices/publish", json={"prices": [{"waste_type_code": "glass_bag", "price_per_kg": 20}]},
                      headers=h.H(yard2))
    assert bad.status_code == 422
    # Household or collector cannot publish prices.
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    assert client.post("/api/v1/yard/prices/publish", json={"prices": [{"waste_type_code": "pet_bag", "price_per_kg": 60}]},
                       headers=h.H(c1)).status_code == 403


def test_price_board_shows_yard_rupees_per_kg_distance_and_date(client):
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    r = client.get("/api/v1/collector/prices", headers=h.H(c1))
    assert r.status_code == 200, r.text
    data = r.json()
    pet_rows = [row for row in data["rows"] if row["waste_type_code"] == "pet_bag"]
    assert len(pet_rows) == 3
    for row in pet_rows:
        for key in ("yard_name", "price_per_kg", "distance_m", "effective_date"):
            assert key in row and row[key] is not None
    # Sorted by price per kg (highest first).
    prices = [row["price_per_kg"] for row in pet_rows]
    assert prices == sorted(prices, reverse=True)
    assert pet_rows[0]["yard_name"].startswith("DEMO") and pet_rows[0]["price_per_kg"] == 58.0
    # Filter by material.
    only_glass = client.get("/api/v1/collector/prices?material=glass_bag", headers=h.H(c1)).json()["rows"]
    assert only_glass and all(row["waste_type_code"] == "glass_bag" for row in only_glass)
    # Yards list for recording a sale comes from the same rows.
    assert {row["yard_name"] for row in pet_rows} == {"DEMO — Dehiwala Recyclers", "DEMO — Colombo Scrap Hub", "DEMO — Wellampitiya Metals"}


def test_sale_value_commission_bounds_and_dispute_resolution(client):
    yard1 = h.staff_login(client, "demo.yard1")["access_token"]
    admin = h.staff_login(client, "demo.admin")["access_token"]
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    yard1_id = h.SEEDED["yards"]["Colombo Scrap Hub"]
    yard2_id = h.SEEDED["yards"]["Wellampitiya Metals"]
    yard2 = h.staff_login(client, "demo.yard2")["access_token"]

    # Publish a clear price: 3 kg at Rs. 45 = Rs. 135 -> 3% commission = Rs. 4.05.
    client.post("/api/v1/yard/prices/publish", json={"prices": [{"waste_type_code": "pet_bag", "price_per_kg": 55}]},
                headers=h.H(yard1))
    created = client.post("/api/v1/collector/sales", json={
        "yard_id": yard1_id, "waste_type_code": "pet_bag", "estimated_kg": 3, "note": "DEMO sale"}, headers=h.H(c1))
    assert created.status_code == 200, created.text
    sale = created.json()
    assert sale["status"] == "pending" and sale["weight_kg"] is None
    # Another yard cannot confirm this sale.
    assert client.post(f"/api/v1/yard/sales/{sale['id']}/confirm", json={"weight_kg": 3}, headers=h.H(yard2)).status_code == 404
    # Collector cannot confirm a sale (the yard enters the actual weight).
    assert client.post(f"/api/v1/yard/sales/{sale['id']}/confirm", json={"weight_kg": 3}, headers=h.H(c1)).status_code == 403
    # Yard enters the weighed amount.
    confirmed = client.post(f"/api/v1/yard/sales/{sale['id']}/confirm", json={"weight_kg": 3.0}, headers=h.H(yard1))
    assert confirmed.status_code == 200, confirmed.text
    data = confirmed.json()
    assert data["weight_kg"] == 3.0 and data["price_per_kg"] == 55.0
    assert data["value_lkr"] == 165.0
    assert data["commission_rate"] == 0.03 and data["commission_lkr"] == 4.95
    assert data["net_lkr"] == 160.05
    assert client.post(f"/api/v1/yard/sales/{sale['id']}/confirm", json={"weight_kg": 3.0}, headers=h.H(yard1)).status_code == 409

    # Commission is 2-5% of the sale value. 3 kg at Rs. 45 -> Rs. 135, 3% -> Rs. 4.05.
    big_change = client.post("/api/v1/yard/prices/publish", json={"prices": [{"waste_type_code": "paper_bag", "price_per_kg": 45}]},
                             headers=h.H(yard1))
    assert big_change.status_code == 409  # 26 -> 45 is a large change, so confirm it
    assert client.post("/api/v1/yard/prices/publish",
                       json={"prices": [{"waste_type_code": "paper_bag", "price_per_kg": 45}], "confirm": True},
                       headers=h.H(yard1)).status_code == 200
    s2 = client.post("/api/v1/collector/sales", json={"yard_id": yard1_id, "waste_type_code": "paper_bag", "estimated_kg": 3},
                     headers=h.H(c1)).json()
    d2 = client.post(f"/api/v1/yard/sales/{s2['id']}/confirm", json={"weight_kg": 3}, headers=h.H(yard1)).json()
    assert d2["value_lkr"] == 135.0 and d2["commission_rate"] == 0.03 and d2["commission_lkr"] == 4.05

    # Rate bounds: outside 2-5% is refused; 5% is accepted.
    bad = client.patch("/api/v1/admin/settings", json={"values": {"commission_rate": 0.09}}, headers=h.H(admin))
    assert bad.status_code == 422
    assert client.patch("/api/v1/admin/settings", json={"values": {"commission_rate": 0.01}}, headers=h.H(admin)).status_code == 422
    assert client.patch("/api/v1/admin/settings", json={"values": {"commission_rate": 0.05}}, headers=h.H(admin)).status_code == 200
    s3 = client.post("/api/v1/collector/sales", json={"yard_id": yard1_id, "waste_type_code": "paper_bag", "estimated_kg": 1},
                     headers=h.H(c1)).json()
    d3 = client.post(f"/api/v1/yard/sales/{s3['id']}/confirm", json={"weight_kg": 1}, headers=h.H(yard1)).json()
    assert d3["commission_rate"] == 0.05 and d3["commission_lkr"] == round(45 * 0.05, 2)

    # Disputed weight goes to admin.
    s4 = client.post("/api/v1/collector/sales", json={"yard_id": yard1_id, "waste_type_code": "pet_bag", "estimated_kg": 4},
                     headers=h.H(c1)).json()
    disp = client.post(f"/api/v1/collector/sales/{s4['id']}/dispute", json={"reason": "Scale showed less"},
                       headers=h.H(c1))
    assert disp.status_code == 200 and disp.json()["status"] == "disputed"
    disputed_list = client.get("/api/v1/admin/sales?status=disputed", headers=h.H(admin))
    assert disputed_list.status_code == 200 and [s["id"] for s in disputed_list.json()["sales"]] == [s4["id"]]
    assert client.post(f"/api/v1/yard/sales/{s4['id']}/confirm", json={"weight_kg": 4}, headers=h.H(yard1)).status_code == 409
    resolved = client.post(f"/api/v1/admin/sales/{s4['id']}/resolve", json={"weight_kg": 2.5, "note": "Re-weighed"},
                           headers=h.H(admin))
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "confirmed" and resolved.json()["value_lkr"] == 137.5

    # Material the yard does not accept is refused.
    assert client.post("/api/v1/collector/sales", json={"yard_id": yard2_id, "waste_type_code": "glass_bag", "estimated_kg": 2},
                       headers=h.H(c1)).status_code == 422

    # Collector earnings summary reconciles with confirmed sales.
    earnings = client.get("/api/v1/collector/earnings", headers=h.H(c1)).json()
    assert earnings["confirmed_value_lkr"] == round(165 + 135 + 45 + 137.5, 2)
    # The disputed sale was resolved after the commission was set to 5%: 137.5 x 0.05 = 6.875 -> stored as 6.88.
    assert earnings["confirmed_commission_lkr"] == round(4.95 + 4.05 + 2.25 + 6.88, 2)
    assert earnings["net_earnings_lkr"] == round(earnings["confirmed_value_lkr"] - earnings["confirmed_commission_lkr"], 2)
    # Yard sees its sales with commission.
    yard_sales = client.get("/api/v1/yard/sales", headers=h.H(yard1)).json()["sales"]
    assert len(yard_sales) == 4 and all(s["status"] == "confirmed" for s in yard_sales)


# --- routing ------------------------------------------------------------------

def test_routing_clusters_into_at_most_three_zones_with_straight_line_fallback(client, monkeypatch):
    admin = h.staff_login(client, "demo.admin")["access_token"]
    c1 = h.collector_login(client, "demo.collector1")["access_token"]
    h.only_available(client, "demo.collector1")
    spots = [(6.9250, 79.8620), (6.9300, 79.8660), (6.9200, 79.8680), (6.9340, 79.8600), (6.9280, 79.8720)]
    for i, (lat, lng) in enumerate(spots, start=1):
        hh = h.activate(client, f"EC1-DEMO{i:06d}", lat=lat, lng=lng)
        req = h.make_pickup(client, hh["access_token"]).json()
        assert req["status"] == "offered", req
        assert h.accept_offer(client, c1, req["id"]).status_code == 200

    # Without OSRM: straight-line order, at most 3 zones.
    route = client.get("/api/v1/collector/route", headers=h.H(c1)).json()
    assert route["engine"] == "straight_line"
    assert route["stop_count"] == 5
    assert 1 <= route["zone_count"] <= 3
    seen = []
    for zone in route["zones"]:
        seqs = [s["sequence"] for s in zone["stops"]]
        assert seqs == list(range(1, len(seqs) + 1))
        assert zone["distance_km"] > 0 and zone["engine"] == "straight_line"
        seen.extend(s["request_id"] for s in zone["stops"])
    assert len(seen) == len(set(seen)) == 5
    assert route["total_distance_km"] > 0

    # Zone count is a setting, capped at 3.
    assert client.patch("/api/v1/admin/settings", json={"values": {"route_max_zones": 2}}, headers=h.H(admin)).status_code == 200
    route2 = client.get("/api/v1/collector/route", headers=h.H(c1)).json()
    assert route2["zone_count"] <= 2
    assert client.patch("/api/v1/admin/settings", json={"values": {"route_max_zones": 4}}, headers=h.H(admin)).status_code == 422

    # OSRM available: stop order comes from the trip service.
    class FakeResponse:
        def __init__(self, payload):
            self._payload = payload

        def read(self):
            return json.dumps(self._payload).encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(url, timeout=None):
        n = url.count(";") + 1
        waypoints = [{"waypoint_index": 0}] + [{"waypoint_index": n - i} for i in range(1, n)]
        return FakeResponse({"waypoints": waypoints, "trips": [{"distance": 12345.0}]})

    monkeypatch.setattr(config, "osrm_url", "http://osrm.test:5000")
    monkeypatch.setattr(routing.urllib.request, "urlopen", fake_urlopen)
    route3 = client.get("/api/v1/collector/route", headers=h.H(c1)).json()
    assert route3["engine"] == "osrm"
    assert all(zone["distance_km"] == 12.35 for zone in route3["zones"])

    # OSRM down -> straight-line fallback.
    def failing_urlopen(url, timeout=None):
        raise OSError("connection refused")

    monkeypatch.setattr(routing.urllib.request, "urlopen", failing_urlopen)
    route4 = client.get("/api/v1/collector/route", headers=h.H(c1)).json()
    assert route4["engine"] == "straight_line" and route4["stop_count"] == 5
    # The household never sees routes.
    hh = h.activate(client, "EC1-DEMO000009")
    assert client.get("/api/v1/collector/route", headers=h.H(hh["access_token"])).status_code == 403


# --- redemption ---------------------------------------------------------------

def test_vouchers_hold_points_are_single_use_and_accrue_settlement(client):
    # 3 large PET bags = 6 units x 50 = 300 points.
    household, c1, req, code, result, event = h.flow_to_credited(
        client, items=[{"waste_type_code": "pet_bag", "bag_size": "large", "bags": 3}])
    assert result["balance"] == 300
    token = household["access_token"]
    presets = client.get("/api/v1/household/redeem-presets", headers=h.H(token)).json()
    assert presets["presets"] == [100, 250, 500]
    partners = client.get("/api/v1/household/partners", headers=h.H(token)).json()["partners"]
    assert len(partners) == 3
    green = h.SEEDED["partners"]["Green Mart"]
    city = h.SEEDED["partners"]["City Grocers"]

    created = client.post("/api/v1/household/vouchers", json={"partner_id": green, "points_cost": 250}, headers=h.H(token))
    assert created.status_code == 200, created.text
    voucher = created.json()
    assert re.fullmatch(r"\d{8}", voucher["code"])
    assert voucher["status"] == "active" and voucher["value_lkr"] == 250.0 and voucher["partner_name"] == "DEMO — Green Mart"
    # Points are held (not yet spent): balance drops by 250 immediately.
    assert client.get("/api/v1/household/points", headers=h.H(token)).json()["balance"] == 50
    # Not enough points for another voucher.
    too_big = client.post("/api/v1/household/vouchers", json={"partner_id": green, "points_cost": 250}, headers=h.H(token))
    assert too_big.status_code == 409 and "more points" in too_big.json()["detail"]
    # Values outside the preset list are refused.
    assert client.post("/api/v1/household/vouchers", json={"partner_id": green, "points_cost": 1}, headers=h.H(token)).status_code == 422

    # Only the issuing store can check or redeem the voucher.
    partner1 = h.staff_login(client, "demo.partner1")["access_token"]
    partner2 = h.staff_login(client, "demo.partner2")["access_token"]
    assert client.post("/api/v1/partner/vouchers/lookup", json={"code": voucher["code"]}, headers=h.H(partner2)).status_code == 404
    look = client.post("/api/v1/partner/vouchers/lookup", json={"code": voucher["code"]}, headers=h.H(partner1)).json()
    assert look["status"] == "active" and look["points_cost"] == 250
    assert client.post("/api/v1/partner/vouchers/redeem", json={"code": voucher["code"]}, headers=h.H(partner2)).status_code == 403
    # Household and collector cannot use the partner endpoints.
    assert client.post("/api/v1/partner/vouchers/redeem", json={"code": voucher["code"]}, headers=h.H(token)).status_code == 403

    redeemed = client.post("/api/v1/partner/vouchers/redeem", json={"code": voucher["code"]}, headers=h.H(partner1))
    assert redeemed.status_code == 200, redeemed.text
    assert redeemed.json()["status"] == "redeemed" and redeemed.json()["value_lkr"] == 250.0
    # Debit on use: balance stays 50; the hold was released against the debit.
    assert client.get("/api/v1/household/points", headers=h.H(token)).json()["balance"] == 50
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    entries = db.query(PointsLedger).filter(PointsLedger.household_id == household["household_id"]).order_by(PointsLedger.created_at).all()
    assert [(e.entry_type, e.points) for e in entries] == [("credit", 300), ("hold", -250), ("debit", -250), ("release", 250)]
    assert sum(e.points for e in entries) == 50
    db.close()
    # A voucher cannot be used twice.
    again = client.post("/api/v1/partner/vouchers/redeem", json={"code": voucher["code"]}, headers=h.H(partner1))
    assert again.status_code == 409 and "already used" in again.json()["detail"]
    # Settlement accrues to the store; partner sees it, admin marks it paid.
    settlements = client.get("/api/v1/partner/settlements", headers=h.H(partner1)).json()["settlements"]
    assert len(settlements) == 1 and settlements[0]["total_amount_lkr"] == 250.0 and settlements[0]["status"] == "pending"
    assert client.get("/api/v1/partner/settlements", headers=h.H(partner2)).json()["settlements"] == []
    admin = h.staff_login(client, "demo.admin")["access_token"]
    paid = client.post(f"/api/v1/admin/settlements/{settlements[0]['id']}/pay", headers=h.H(admin))
    assert paid.status_code == 200 and paid.json()["status"] == "paid"
    assert client.post(f"/api/v1/admin/settlements/{settlements[0]['id']}/pay", headers=h.H(admin)).status_code == 409
    # Another household cannot see vouchers or points of this household.
    other = h.activate(client, "EC1-DEMO000002")
    assert client.get("/api/v1/household/vouchers", headers=h.H(other["access_token"])).json()["vouchers"] == []
    assert client.get("/api/v1/household/points", headers=h.H(other["access_token"])).json()["balance"] == 0


def test_expired_voucher_releases_held_points(client):
    household, c1, req, code, result, event = h.flow_to_credited(
        client, items=[{"waste_type_code": "pet_bag", "bag_size": "large", "bags": 3}])
    token = household["access_token"]
    green = h.SEEDED["partners"]["Green Mart"]
    partner1 = h.staff_login(client, "demo.partner1")["access_token"]
    voucher = client.post("/api/v1/household/vouchers", json={"partner_id": green, "points_cost": 100}, headers=h.H(token)).json()
    assert client.get("/api/v1/household/points", headers=h.H(token)).json()["balance"] == 200
    # Make it expired, as the worker would find it later.
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    row = db.get(Voucher, voucher["id"])
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()
    expired = client.post("/api/v1/partner/vouchers/redeem", json={"code": voucher["code"]}, headers=h.H(partner1))
    assert expired.status_code == 410 and "expired" in expired.json()["detail"]
    assert client.get("/api/v1/household/points", headers=h.H(token)).json()["balance"] == 300
    vouchers_list = client.get("/api/v1/household/vouchers", headers=h.H(token)).json()["vouchers"]
    assert vouchers_list[0]["status"] == "expired"
    # The worker task also expires active vouchers and releases points.
    v2 = client.post("/api/v1/household/vouchers", json={"partner_id": green, "points_cost": 100}, headers=h.H(token)).json()
    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    row = db.get(Voucher, v2["id"])
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db.commit()
    count = vouchers.expire_vouchers(db, datetime.now(timezone.utc))
    db.commit()
    db.close()
    assert count == 1
    assert client.get("/api/v1/household/points", headers=h.H(token)).json()["balance"] == 300


def test_kiosk_uses_sticker_and_redemption_pin_with_lockout(client):
    household, c1, req, code, result, event = h.flow_to_credited(
        client, items=[{"waste_type_code": "pet_bag", "bag_size": "large", "bags": 3}])
    green = h.SEEDED["partners"]["Green Mart"]
    ok = client.post("/api/v1/kiosk/balance", json={"sticker_id": "EC1-DEMO000001", "redemption_pin": "1234"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["points_balance"] == 300 and ok.json()["redeem_presets"][0] == {"points": 100, "value_lkr": 100.0}
    made = client.post("/api/v1/kiosk/vouchers", json={"sticker_id": "EC1-DEMO000001", "redemption_pin": "1234",
                                                       "partner_id": green, "points_cost": 100})
    assert made.status_code == 200, made.text
    assert re.fullmatch(r"\d{8}", made.json()["code"]) and made.json()["points_balance"] == 200
    # Wrong PIN five times locks the kiosk PIN for a while.
    wrong = "9999" if "1234" != "9999" else "8888"
    for _ in range(5):
        r = client.post("/api/v1/kiosk/balance", json={"sticker_id": "EC1-DEMO000001", "redemption_pin": wrong})
        assert r.status_code == 401
    locked = client.post("/api/v1/kiosk/balance", json={"sticker_id": "EC1-DEMO000001", "redemption_pin": "1234"})
    assert locked.status_code == 429
    # Unknown sticker.
    assert client.post("/api/v1/kiosk/balance", json={"sticker_id": "EC1-NOPE00000000", "redemption_pin": "1234"}).status_code == 404


# --- reports ------------------------------------------------------------------

def _new_collector(client, username: str) -> str:
    admin = h.staff_login(client, "demo.admin")["access_token"]
    r = client.post("/api/v1/admin/collectors", json={
        "username": username, "password": "demo-pass-2026", "display_name": f"DEMO {username}",
        "vehicle_type": "handcart", "capacity_kg": 100, "district": "Colombo", "lat": 6.928, "lng": 79.862,
    }, headers=h.H(admin))
    assert r.status_code == 200, r.text
    return username


def _make_five_pet_households(client):
    """Five credited PET households (3 kg estimated each) on Colombo with five different collectors."""
    spots = [(6.9271, 79.8612), (6.9300, 79.8650), (6.9220, 79.8600), (6.9330, 79.8700), (6.9250, 79.8580)]
    names = ["demo.collector1", "demo.collector2", "demo.collector3", _new_collector(client, "report.c4"),
             _new_collector(client, "report.c5")]
    created = []
    for i, (lat, lng) in enumerate(spots, start=1):
        username = names[i - 1]
        household, c1, req, code, result, event = h.flow_to_credited(
            client, sticker=f"EC1-DEMO{i:06d}", collector=username, lat=lat, lng=lng)
        assert result["status"] == "credited", result
        created.append((household, username, lat, lng))
    return created


def test_recovery_report_keeps_weights_separate_suppresses_small_groups_and_exports(client):
    _make_five_pet_households(client)
    # One extra household with only paper -> small group (1 household) must be suppressed.
    paper_collector = _new_collector(client, "report.c6")
    hh_paper, _, _, _, paper_result, _ = h.flow_to_credited(
        client, sticker="EC1-DEMO000006", collector=paper_collector, items=[
            {"waste_type_code": "paper_bag", "bag_size": "medium", "bags": 1}], lat=6.9260, lng=79.8630)
    assert paper_result["status"] == "credited"

    # Weighed weights: confirmed yard sales by five different collectors (PET) and one collector (glass).
    admin = h.staff_login(client, "demo.admin")["access_token"]
    yard1 = h.staff_login(client, "demo.yard1")["access_token"]
    yard1_id = h.SEEDED["yards"]["Colombo Scrap Hub"]
    for i in range(1, 6):
        username = f"weigh.collector{i}"
        created = client.post("/api/v1/admin/collectors", json={
            "username": username, "password": "weigh-pass-2026", "display_name": f"DEMO Weigher {i}",
            "vehicle_type": "handcart", "capacity_kg": 100, "district": "Colombo",
        }, headers=h.H(admin))
        assert created.status_code == 200, created.text
        tok = h.collector_login(client, username, "weigh-pass-2026")["access_token"]
        sale = client.post("/api/v1/collector/sales", json={
            "yard_id": yard1_id, "waste_type_code": "pet_bag", "estimated_kg": 2}, headers=h.H(tok)).json()
        confirmed = client.post(f"/api/v1/yard/sales/{sale['id']}/confirm", json={"weight_kg": 2.0}, headers=h.H(yard1))
        assert confirmed.status_code == 200, confirmed.text
    glass_tok_c = client.post("/api/v1/admin/collectors", json={
        "username": "weigh.glass", "password": "weigh-pass-2026", "display_name": "DEMO Glass Weigher",
        "vehicle_type": "handcart", "capacity_kg": 100, "district": "Colombo",
    }, headers=h.H(admin))
    assert glass_tok_c.status_code == 200
    glass_tok = h.collector_login(client, "weigh.glass", "weigh-pass-2026")["access_token"]
    glass_sale = client.post("/api/v1/collector/sales", json={
        "yard_id": yard1_id, "waste_type_code": "glass_bag", "estimated_kg": 4}, headers=h.H(glass_tok)).json()
    assert client.post(f"/api/v1/yard/sales/{glass_sale['id']}/confirm", json={"weight_kg": 4.0}, headers=h.H(yard1)).status_code == 200

    brand = h.staff_login(client, "demo.brand")["access_token"]
    r = client.get("/api/v1/reports/recovery", headers=h.H(brand))
    assert r.status_code == 200, r.text
    data = r.json()
    est, weighed = data["estimated"], data["weighed"]
    pet = [g for g in est["groups"] if g["material"] == "pet_bag"]
    assert len(pet) == 1
    assert pet[0]["suppressed"] is False and pet[0]["households"] == 5 and pet[0]["transactions"] == 5
    assert pet[0]["estimated_kg"] == 15.0 and pet[0]["district"] == "Colombo"
    paper = [g for g in est["groups"] if g["material"] == "paper_bag"]
    assert len(paper) == 1 and paper[0]["suppressed"] is True
    assert paper[0]["households"] is None and paper[0]["estimated_kg"] is None and paper[0]["transactions"] is None
    assert est["totals"]["estimated_kg"] == 15.0 and est["suppressed_groups"] == 1
    assert est["source"] == "pickup bag presets"
    # Weighed: 5 collectors x 2 kg at the seeded Rs. 55/kg -> 10 kg, Rs. 550.
    wpet = [g for g in weighed["groups"] if g["material"] == "pet_bag"][0]
    assert wpet["suppressed"] is False and wpet["collectors"] == 5 and wpet["sales"] == 5
    assert wpet["weighed_kg"] == 10.0 and wpet["value_lkr"] == 550.0
    wglass = [g for g in weighed["groups"] if g["material"] == "glass_bag"][0]
    assert wglass["suppressed"] is True and wglass["weighed_kg"] is None and wglass["collectors"] is None
    assert weighed["totals"]["weighed_kg"] == 10.0 and weighed["totals"]["value_lkr"] == 550.0
    assert weighed["source"] == "scrap yard scales"
    # The two weight types are never added together or mixed.
    assert "estimated_kg" not in weighed["totals"] and "weighed_kg" not in est["totals"]
    assert "total_kg" not in data and "combined_kg" not in data
    assert "method_note" in data and "never added together" in data["method_note"]
    assert re.fullmatch(r"[0-9a-f]{64}", data["record_hash"])

    # Filters: district and material.
    kandy = client.get("/api/v1/reports/recovery?district=Kandy", headers=h.H(brand)).json()
    assert kandy["estimated"]["groups"] == [] and kandy["weighed"]["groups"] == []
    kandy["record_hash"] != data["record_hash"]
    only_paper = client.get("/api/v1/reports/recovery?material=paper_bag", headers=h.H(brand)).json()
    assert [g["material"] for g in only_paper["estimated"]["groups"]] == ["paper_bag"]
    assert only_paper["weighed"]["groups"] == []
    bad_range = client.get("/api/v1/reports/recovery?date_from=2026-05-01&date_to=2026-04-01", headers=h.H(brand))
    assert bad_range.status_code == 422

    # CSV export with method note and record hash.
    csv_resp = client.get("/api/v1/reports/recovery/export?format=csv", headers=h.H(brand))
    assert csv_resp.status_code == 200 and csv_resp.headers["content-type"].startswith("text/csv")
    csv_text = csv_resp.text
    assert "ESTIMATED (pickup bag presets)" in csv_text and "WEIGHED (scrap yard scales)" in csv_text
    assert "not comparable" in csv_text and "hidden" in csv_text
    assert data["record_hash"] in csv_text
    assert "attachment" in csv_resp.headers["content-disposition"]
    # PDF export.
    pdf_resp = client.get("/api/v1/reports/recovery/export?format=pdf", headers=h.H(brand))
    assert pdf_resp.status_code == 200 and pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")
    # Exports and views are audited.
    audit = client.get("/api/v1/admin/audit?limit=200", headers=h.H(admin)).json()["entries"]
    actions = [a["action"] for a in audit]
    assert "report.recovery.viewed" in actions and "report.recovery.exported" in actions


def test_coverage_report_for_councils_and_role_access(client):
    _make_five_pet_households(client)
    # A small ward (one household, no pickup) must be hidden.
    h.activate(client, "EC1-DEMO000007", ward="Tiny Ward")
    council = h.staff_login(client, "demo.council")["access_token"]
    r = client.get("/api/v1/reports/coverage", headers=h.H(council))
    assert r.status_code == 200, r.text
    data = r.json()
    ward1 = [w for w in data["wards"] if w["ward"] == "Ward 1"]
    assert len(ward1) == 1 and ward1[0]["suppressed"] is False
    assert ward1[0]["households"] == 5 and ward1[0]["requests"] == 5 and ward1[0]["credited_pickups"] == 5
    assert ward1[0]["district"] == "Colombo" and ward1[0]["last_pickup"] is not None
    tiny = [w for w in data["wards"] if w["ward"] == "Tiny Ward"][0]
    assert tiny["suppressed"] is True and tiny["households"] is None and tiny["requests"] is None
    assert data["suppressed_wards"] == 1
    district = [d for d in data["districts"] if d["district"] == "Colombo"][0]
    assert district["households"] == 5 and district["credited_pickups"] == 5
    assert re.fullmatch(r"[0-9a-f]{64}", data["record_hash"])
    csv_resp = client.get("/api/v1/reports/coverage/export?format=csv", headers=h.H(council))
    assert csv_resp.status_code == 200 and data["record_hash"] in csv_resp.text and "hidden" in csv_resp.text
    pdf_resp = client.get("/api/v1/reports/coverage/export?format=pdf", headers=h.H(council))
    assert pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF")

    # Role access: brand cannot read coverage; households, collectors, partners and yards cannot read reports.
    brand = h.staff_login(client, "demo.brand")["access_token"]
    partner = h.staff_login(client, "demo.partner1")["access_token"]
    yard = h.staff_login(client, "demo.yard1")["access_token"]
    collector = h.collector_login(client, "demo.collector1")["access_token"]
    hh = h.activate(client, "EC1-DEMO000008")
    assert client.get("/api/v1/reports/coverage", headers=h.H(brand)).status_code == 403
    for tok in (partner, yard, collector, hh["access_token"]):
        assert client.get("/api/v1/reports/recovery", headers=h.H(tok)).status_code == 403
        assert client.get("/api/v1/reports/coverage", headers=h.H(tok)).status_code == 403
    assert client.get("/api/v1/reports/recovery").status_code == 401


# --- admin and seed -----------------------------------------------------------

def test_admin_onboarding_settings_rates_stickers_and_audit(client):
    admin = h.staff_login(client, "demo.admin")["access_token"]
    yard = h.staff_login(client, "demo.yard1")["access_token"]
    partner = h.staff_login(client, "demo.partner1")["access_token"]

    # Role walls.
    assert client.get("/api/v1/admin/settings", headers=h.H(yard)).status_code == 403
    assert client.patch("/api/v1/admin/settings", json={"values": {"code_ttl_minutes": 10}}, headers=h.H(yard)).status_code == 403
    assert client.get("/api/v1/admin/collectors", headers=h.H(partner)).status_code == 403
    assert client.post("/api/v1/admin/collectors", json={
        "username": "x.user", "password": "longpassword", "display_name": "DEMO X", "district": "Colombo"},
        headers=h.H(partner)).status_code == 403

    # Settings validation.
    for bad_values in ({"matching_radius_m": 10}, {"code_ttl_minutes": 0}, {"unknown_key": 1}, {"voucher_presets": [0]},
                       {"voucher_presets": []}, {"suppression_min_households": 1}, {"offer_timeout_minutes": 500}):
        r = client.patch("/api/v1/admin/settings", json={"values": bad_values}, headers=h.H(admin))
        assert r.status_code == 422, (bad_values, r.text)
    ok = client.patch("/api/v1/admin/settings", json={"values": {"code_ttl_minutes": 10, "matching_radius_m": 1500}},
                      headers=h.H(admin))
    assert ok.status_code == 200
    assert ok.json()["settings"]["code_ttl_minutes"] == 10 and ok.json()["settings"]["matching_radius_m"] == 1500.0
    assert client.get("/api/v1/admin/settings", headers=h.H(admin)).json()["settings"]["code_ttl_minutes"] == 10

    # Onboard a collector, then deactivate the account.
    created = client.post("/api/v1/admin/collectors", json={
        "username": "new.collector", "password": "collector-pass-1", "display_name": "DEMO New Collector",
        "vehicle_type": "bike", "capacity_kg": 25, "district": "Colombo", "lat": 6.927, "lng": 79.865,
    }, headers=h.H(admin))
    assert created.status_code == 200, created.text
    new_id = created.json()["id"]
    assert "password_hash" not in created.json()
    tok = h.collector_login(client, "new.collector", "collector-pass-1")["access_token"]
    assert client.get("/api/v1/collector/me", headers=h.H(tok)).status_code == 200
    assert client.post("/api/v1/admin/collectors", json={
        "username": "new.collector", "password": "collector-pass-1", "display_name": "DEMO Dup", "district": "Colombo"},
        headers=h.H(admin)).status_code == 409
    off = client.patch(f"/api/v1/admin/collectors/{new_id}", json={"active": False}, headers=h.H(admin))
    assert off.status_code == 200 and off.json()["active"] is False
    assert client.get("/api/v1/collector/me", headers=h.H(tok)).status_code == 401
    r = client.post("/api/v1/auth/collector/login", json={"username": "new.collector", "password": "collector-pass-1"})
    assert r.status_code == 401

    # Rates: effective-dated, cannot overlap backwards.
    rates = client.get("/api/v1/admin/waste-types", headers=h.H(admin)).json()["waste_types"]
    assert len(rates) == 7
    back = client.post("/api/v1/admin/waste-types/rates", json={
        "waste_type_code": "pet_bag", "points_per_unit": 70, "effective_from": "2025-12-01"}, headers=h.H(admin))
    assert back.status_code == 409
    unknown = client.post("/api/v1/admin/waste-types/rates", json={
        "waste_type_code": "e_waste", "points_per_unit": 70, "effective_from": "2026-06-01"}, headers=h.H(admin))
    assert unknown.status_code == 404
    new_rate = client.post("/api/v1/admin/waste-types/rates", json={
        "waste_type_code": "glass_bag", "points_per_unit": 35, "effective_from": "2026-06-01", "estimated_kg_per_unit": 4.5},
        headers=h.H(admin))
    assert new_rate.status_code == 200 and new_rate.json()["points_per_unit"] == 35

    # Stickers: generate, list, activate, revoke.
    gen = client.post("/api/v1/admin/stickers/generate", json={"count": 3}, headers=h.H(admin))
    assert gen.status_code == 200
    codes = gen.json()["codes"]
    assert len(set(codes)) == 3 and all(re.fullmatch(r"EC1-[A-Z2-9]{12}", c) for c in codes)
    unused = client.get("/api/v1/admin/stickers?status=unused", headers=h.H(admin)).json()["stickers"]
    assert set(codes).issubset({s["code"] for s in unused})
    activated = h.activate(client, codes[0])
    assert activated["household_id"]
    assert client.post(f"/api/v1/admin/stickers/{codes[1]}/revoke", headers=h.H(admin)).status_code == 200
    r = client.post("/api/v1/auth/sticker/activate", json={
        "sticker_id": codes[1], "language": "si", "lat": 6.9271, "lng": 79.8612, "consent": True, "redemption_pin": "4321"})
    assert r.status_code == 409 and "revoked" in r.json()["detail"]

    # Overview and audit trail.
    overview = client.get("/api/v1/admin/overview", headers=h.H(admin)).json()
    assert overview["households"] == 1 and overview["collectors_active"] == 4 and overview["yards"] == 3
    audit = client.get("/api/v1/admin/audit?limit=100", headers=h.H(admin)).json()["entries"]
    actions = {a["action"] for a in audit}
    for expected in ("collector.created", "collector.updated", "settings.updated", "stickers.generated",
                     "sticker.revoked", "rate.created", "sticker.activated"):
        assert expected in actions, expected


def test_seed_data_is_clearly_marked_demo(client):
    from sqlalchemy import select

    db = SessionLocal()
    set_context(db, SYSTEM_PRINCIPAL)
    for c in db.execute(select(models.Collector)).scalars().all():
        assert c.display_name.startswith("DEMO") and c.username.startswith("demo.")
    for s in db.execute(select(models.StaffUser)).scalars().all():
        assert s.display_name.startswith("DEMO") and s.username.startswith("demo.")
    for y in db.execute(select(models.ScrapYard)).scalars().all():
        assert y.name.startswith("DEMO —")
    for p in db.execute(select(models.Partner)).scalars().all():
        assert p.name.startswith("DEMO —")
    stickers = db.execute(select(models.QrSticker)).scalars().all()
    assert len(stickers) == 10 and all(s.code.startswith("EC1-DEMO") for s in stickers)
    # Seed is idempotent.
    assert seed_demo(db) is False
    db.close()
    assert DEMO_PASSWORD == "demo-pass-2026"
    # All demo staff and collectors can sign in with the documented demo password.
    for username in ("demo.admin", "demo.yard1", "demo.partner1", "demo.brand", "demo.council"):
        assert h.staff_login(client, username)["role"]
    for i in range(1, 5):
        assert h.collector_login(client, f"demo.collector{i}")["display_name"].startswith("DEMO")
