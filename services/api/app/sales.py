"""Scrap yard prices, sales, commission and dispute resolution."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from .audit import audit
from .constants import COLOMBO
from .models import Collector, Commission, DailyPrice, Sale, ScrapYard, StaffUser, WasteType, utcnow
from .points import get_rate
from .settings_service import get_settings


class MarketError(Exception):
    def __init__(self, code: str, status: int = 400, message: str | None = None, detail=None):
        super().__init__(code)
        self.code = code
        self.status = status
        self.message = message or code
        self.detail = detail


def create_sale(db, collector: Collector, yard_id: str, waste_type_code: str, estimated_kg: float,
                note: str | None = None, now: datetime | None = None) -> Sale:
    now = now or utcnow()
    yard = db.get(ScrapYard, yard_id)
    if yard is None or not yard.active:
        raise MarketError("yard_not_found", 404, "This scrap yard is not available.")
    local_date = now.astimezone(COLOMBO).date()
    try:
        wt = get_rate(db, waste_type_code, local_date)
    except ValueError:
        raise MarketError("unknown_material", 422, "Choose a valid material.")
    if waste_type_code not in (yard.accepted_materials or []):
        raise MarketError("material_not_accepted", 422, "This yard does not accept that material.")
    sale = Sale(collector_id=collector.id, yard_id=yard.id, waste_type_id=wt.id,
                estimated_kg=round(float(estimated_kg), 2), status="pending", note=note)
    db.add(sale)
    db.flush()
    audit(db, "collector", collector.id, "sale.created", "sale", sale.id,
          {"yard_id": yard.id, "material": waste_type_code, "estimated_kg": sale.estimated_kg})
    return sale


def _commission_rate(db, yard: ScrapYard) -> float:
    s = get_settings(db)
    rate = yard.commission_rate if yard.commission_rate is not None else float(s["commission_rate"])
    return min(max(float(rate), float(s["commission_min"])), float(s["commission_max"]))


def _latest_price(db, yard_id: str, waste_type_id: str, on_date) -> DailyPrice | None:
    return (
        db.execute(
            select(DailyPrice)
            .where(DailyPrice.yard_id == yard_id, DailyPrice.waste_type_id == waste_type_id,
                   DailyPrice.effective_date <= on_date)
            .order_by(DailyPrice.effective_date.desc())
        )
        .scalars()
        .first()
    )


def _previous_price(db, yard_id: str, waste_type_id: str, before_date) -> DailyPrice | None:
    return (
        db.execute(
            select(DailyPrice)
            .where(DailyPrice.yard_id == yard_id, DailyPrice.waste_type_id == waste_type_id,
                   DailyPrice.effective_date < before_date)
            .order_by(DailyPrice.effective_date.desc())
        )
        .scalars()
        .first()
    )


def _apply_weighing(db, sale: Sale, weight_kg: float, staff_id: str | None, now: datetime) -> None:
    local_date = now.astimezone(COLOMBO).date()
    price = _latest_price(db, sale.yard_id, sale.waste_type_id, local_date)
    if price is None:
        raise MarketError("no_price", 409, "This yard has no price for that material today. Publish a price first.")
    yard = db.get(ScrapYard, sale.yard_id)
    rate = _commission_rate(db, yard) if yard else 0.03
    value = round(float(weight_kg) * float(price.price_per_kg), 2)
    amount = round(value * rate, 2)
    sale.weight_kg = round(float(weight_kg), 2)
    sale.price_per_kg = float(price.price_per_kg)
    sale.value = value
    sale.status = "confirmed"
    sale.confirmed_at = now
    sale.confirmed_by = staff_id
    existing = db.execute(select(Commission).where(Commission.sale_id == sale.id)).scalars().first()
    if existing is None:
        db.add(Commission(sale_id=sale.id, rate=rate, amount=amount))
    else:
        existing.rate = rate
        existing.amount = amount
    db.flush()


def confirm_sale(db, sale: Sale, weight_kg: float, staff: StaffUser, now: datetime | None = None) -> Sale:
    now = now or utcnow()
    if sale.yard_id != staff.yard_id:
        raise MarketError("forbidden", 403, "This sale belongs to another yard.")
    if sale.status == "confirmed":
        raise MarketError("already_confirmed", 409, "This sale is already confirmed.")
    if sale.status == "disputed":
        raise MarketError("sale_disputed", 409, "This sale is disputed. An admin must resolve it.")
    _apply_weighing(db, sale, weight_kg, staff.id, now)
    audit(db, "yard", staff.id, "sale.confirmed", "sale", sale.id,
          {"weight_kg": sale.weight_kg, "price_per_kg": sale.price_per_kg, "value": sale.value})
    return sale


def dispute_sale(db, sale: Sale, reason: str, actor_type: str, actor_id: str) -> Sale:
    if sale.status == "confirmed":
        raise MarketError("already_confirmed", 409, "Confirmed sales go to an admin for correction.")
    sale.status = "disputed"
    sale.dispute_reason = reason
    db.flush()
    audit(db, actor_type, actor_id, "sale.disputed", "sale", sale.id, {"reason": reason})
    return sale


def admin_resolve_dispute(db, sale: Sale, weight_kg: float, admin: StaffUser, note: str | None = None,
                          now: datetime | None = None) -> Sale:
    now = now or utcnow()
    if sale.status != "disputed":
        raise MarketError("not_disputed", 409, "This sale is not disputed.")
    _apply_weighing(db, sale, weight_kg, admin.id, now)
    audit(db, "admin", admin.id, "sale.resolved", "sale", sale.id,
          {"weight_kg": sale.weight_kg, "value": sale.value, "note": note})
    return sale


def publish_prices(db, yard: ScrapYard, staff: StaffUser, prices: list, confirm: bool = False,
                   now: datetime | None = None) -> dict:
    """Publish today's price per kg. An unusually large change needs confirm=true."""
    now = now or utcnow()
    s = get_settings(db)
    today = now.astimezone(COLOMBO).date()
    alert_pct = float(s["price_change_alert_pct"])
    accepted = list(yard.accepted_materials or [])
    prepared = []
    warnings = []
    for item in prices:
        code = item.waste_type_code
        if code not in accepted:
            raise MarketError("material_not_accepted", 422, f"This yard does not accept {code}.")
        try:
            wt = get_rate(db, code, today)
        except ValueError:
            raise MarketError("unknown_material", 422, f"Unknown material: {code}.")
        # Compare with the price in force right now (today's row if any, else the last published day).
        previous = _latest_price(db, yard.id, wt.id, today)
        if previous is not None:
            old = float(previous.price_per_kg)
            change = abs(float(item.price_per_kg) - old) / old if old > 0 else 0.0
            if change > alert_pct:
                warnings.append({"material": code, "old_price": old, "new_price": float(item.price_per_kg),
                                 "change_pct": round(change * 100, 1)})
        prepared.append((wt, float(item.price_per_kg)))
    if warnings and not confirm:
        raise MarketError("confirm_required", 409,
                          "This is a large price change. Confirm it to publish.", detail={"confirm": warnings})
    published = []
    for wt, price in prepared:
        row = (
            db.execute(
                select(DailyPrice).where(DailyPrice.yard_id == yard.id, DailyPrice.waste_type_id == wt.id,
                                         DailyPrice.effective_date == today)
            )
            .scalars()
            .first()
        )
        if row is None:
            row = DailyPrice(yard_id=yard.id, waste_type_id=wt.id, price_per_kg=price, effective_date=today,
                             published_at=now, published_by=staff.id)
            db.add(row)
        else:
            row.price_per_kg = price
            row.published_at = now
            row.published_by = staff.id
        published.append({"waste_type_code": wt.code, "price_per_kg": price, "effective_date": today.isoformat()})
    db.flush()
    audit(db, "yard", staff.id, "prices.published", "scrap_yard", yard.id, {"prices": published})
    return {"published": published, "confirmed_large_change": bool(warnings and confirm),
            "warnings": warnings}


def best_prices(db, lat: float, lng: float, radius_m: float, material: str | None = None,
                now: datetime | None = None) -> list[dict]:
    """Best current prices within radius: yard, Rs./kg, distance, date."""
    from .geo import haversine_m

    now = now or utcnow()
    today = now.astimezone(COLOMBO).date()
    yards = db.execute(select(ScrapYard).where(ScrapYard.active.is_(True))).scalars().all()
    types = {wt.id: wt for wt in db.execute(select(WasteType)).scalars().all()}
    rows = []
    for yard in yards:
        d = haversine_m(lat, lng, yard.lat, yard.lng)
        if d > radius_m:
            continue
        for wt_id, wt in types.items():
            if material and wt.code != material:
                continue
            if wt.code not in (yard.accepted_materials or []):
                continue
            price = _latest_price(db, yard.id, wt.id, today)
            if price is None or price.effective_date < today - (today - today):  # always current-or-latest
                pass
            if price is None:
                continue
            rows.append({
                "yard_id": yard.id,
                "yard_name": yard.name,
                "district": yard.district,
                "yard_lat": yard.lat,
                "yard_lng": yard.lng,
                "waste_type_code": wt.code,
                "material_name": wt.name_en,
                "category": wt.category,
                "price_per_kg": float(price.price_per_kg),
                "effective_date": price.effective_date.isoformat(),
                "distance_m": round(d, 1),
            })
    rows.sort(key=lambda r: (-r["price_per_kg"], r["distance_m"], r["yard_id"]))
    return rows
