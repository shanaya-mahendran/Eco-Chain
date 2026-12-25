"""DEMO seed data. Every person and business name starts with DEMO and is not real data.

Accounts (demo only, password: demo-pass-2026):
  demo.admin      admin (web portal)
  demo.yard       scrap yard staff   -> DEMO — Colombo Scrap Hub
  demo.partner    partner store staff -> DEMO — Green Mart
  demo.brand      brand dashboard user
  demo.council    council dashboard user
  demo.collector1 .. demo.collector4  collectors (collector app)
Stickers: EC1-DEMO000001 .. EC1-DEMO000010 (unused, ready to activate)
"""
from __future__ import annotations

import os

from datetime import date, timedelta

from sqlalchemy import func, select

from . import points, security
from .constants import COLOMBO, DEFAULT_WASTE_TYPES
from .db import set_context
from .models import (
    Collector,
    DailyPrice,
    Organisation,
    Partner,
    QrSticker,
    ScrapYard,
    StaffUser,
    WasteType,
    utcnow,
)
from .security import SYSTEM_PRINCIPAL

DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "demo-pass-2026")
DEMO_NOTE = "DEMO seed data - not real"


def _staff(db, org, username: str, role: str, display_name: str, yard=None, partner=None) -> StaffUser:
    row = StaffUser(
        org_id=org.id if org else None,
        yard_id=yard.id if yard else None,
        partner_id=partner.id if partner else None,
        username=username,
        email=f"{username}@demo.eco.local",
        password_hash=security.hash_secret(DEMO_PASSWORD),
        role=role,
        display_name=display_name,
        active=True,
    )
    db.add(row)
    db.flush()
    return row


def seed_demo(db) -> bool:
    """Create DEMO data once. Returns True when rows were created."""
    set_context(db, SYSTEM_PRINCIPAL)
    if db.execute(select(func.count()).select_from(Collector)).scalar_one() > 0:
        return False
    today = utcnow().astimezone(COLOMBO).date()

    # Effective-dated points rates (product rules, not placeholders).
    for code, category, name, unit_label, kg, pts in DEFAULT_WASTE_TYPES:
        db.add(WasteType(code=code, category=category, name_en=name, unit_label=unit_label,
                         estimated_kg_per_unit=kg, points_per_unit=pts, effective_from=date(2026, 1, 1), active=True))
    db.flush()

    # Platform admin.
    platform = Organisation(name="EcoChain platform (DEMO)", type="platform", district="Colombo")
    db.add(platform)
    db.flush()
    _staff(db, platform, "demo.admin", "admin", "DEMO Admin")

    # Brand and council organisations.
    brand_org = Organisation(name="DEMO — Lanka Beverages (demo brand)", type="brand", district="Colombo")
    council_org = Organisation(name="DEMO — Colombo Municipal Council (demo council)", type="council", district="Colombo")
    db.add_all([brand_org, council_org])
    db.flush()
    _staff(db, brand_org, "demo.brand", "brand", "DEMO Brand Manager")
    _staff(db, council_org, "demo.council", "council", "DEMO Council Officer")

    # Scrap yards with DEMO prices.
    yards_spec = [
        ("DEMO — Colombo Scrap Hub", "Colombo", 6.9350, 79.8750,
         ["pet_bag", "hdpe_bag", "rigid_bag", "mixed_bag", "glass_bag", "metal_bag", "paper_bag"],
         {"pet_bag": 55, "hdpe_bag": 72, "rigid_bag": 30, "mixed_bag": 18, "glass_bag": 22, "metal_bag": 105, "paper_bag": 26}),
        ("DEMO — Wellampitiya Metals", "Colombo", 6.9580, 79.9150,
         ["pet_bag", "hdpe_bag", "metal_bag", "paper_bag"],
         {"pet_bag": 50, "hdpe_bag": 68, "metal_bag": 118, "paper_bag": 22}),
        ("DEMO — Dehiwala Recyclers", "Colombo", 6.8510, 79.8650,
         ["pet_bag", "glass_bag", "metal_bag", "mixed_bag"],
         {"pet_bag": 58, "glass_bag": 24, "metal_bag": 100, "mixed_bag": 16}),
    ]
    first_yard = None
    for idx, (name, district, lat, lng, materials, prices) in enumerate(yards_spec, start=1):
        yard = ScrapYard(name=name, district=district, lat=lat, lng=lng, accepted_materials=materials, active=True)
        db.add(yard)
        db.flush()
        if first_yard is None:
            first_yard = yard
        org = Organisation(name=name, type="yard", district=district)
        db.add(org)
        db.flush()
        _staff(db, org, f"demo.yard{idx}", "yard", f"DEMO Yard Staff {idx}", yard=yard)
        for code, price in prices.items():
            wt = points.get_rate(db, code, today)
            db.add(DailyPrice(yard_id=yard.id, waste_type_id=wt.id, price_per_kg=float(price), effective_date=today))

    # Partner stores.
    partners_spec = [
        ("DEMO — Green Mart", "Colombo", "12 Demo Road, Colombo 05"),
        ("DEMO — City Grocers", "Colombo", "48 Sample Street, Colombo 06"),
        ("DEMO — Lake Road Pharmacy", "Colombo", "7 Example Lane, Colombo 03"),
    ]
    first_partner = None
    for idx, (name, district, address) in enumerate(partners_spec, start=1):
        partner = Partner(name=name, district=district, address=address, active=True)
        db.add(partner)
        db.flush()
        if first_partner is None:
            first_partner = partner
        org = Organisation(name=name, type="partner", district=district)
        db.add(org)
        db.flush()
        _staff(db, org, f"demo.partner{idx}", "partner", f"DEMO Store Staff {idx}", partner=partner)

    # Collectors around Colombo (DEMO).
    collectors_spec = [
        ("demo.collector1", "DEMO Kasun", "handcart", 60, 6.9270, 79.8650, True),
        ("demo.collector2", "DEMO Nimal", "three_wheeler", 150, 6.9400, 79.8800, True),
        ("demo.collector3", "DEMO Farhan", "bike", 30, 6.9100, 79.8700, True),
        ("demo.collector4", "DEMO Ruwan", "van", 400, 6.9600, 79.8500, False),
    ]
    for username, display_name, vehicle, capacity, lat, lng, available in collectors_spec:
        db.add(Collector(
            username=username, email=f"{username}@demo.eco.local", password_hash=security.hash_secret(DEMO_PASSWORD),
            display_name=display_name, vehicle_type=vehicle, capacity_kg=capacity, district="Colombo",
            lat=lat, lng=lng, active=True, available=available,
        ))

    # Unused DEMO stickers.
    for i in range(1, 11):
        db.add(QrSticker(code=f"EC1-DEMO{i:06d}", status="unused"))
    db.flush()
    return True


__all__ = ["seed_demo", "DEMO_PASSWORD", "DEMO_NOTE", "first_ids"]


def first_ids(db) -> dict:
    """Helper used by docs and dev scripts."""
    yard = db.execute(select(ScrapYard).order_by(ScrapYard.created_at)).scalars().first()
    partner = db.execute(select(Partner).order_by(Partner.created_at)).scalars().first()
    return {"yard_id": yard.id if yard else None, "partner_id": partner.id if partner else None}
