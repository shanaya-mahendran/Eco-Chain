"""Waste types, effective-dated rates, points calculation and ledger helpers."""
from __future__ import annotations

from datetime import date

from sqlalchemy import func, or_, select

from .constants import BAG_SIZE_FACTOR
from .models import PointsLedger, WasteType


def _item_field(item, name):
    return item[name] if isinstance(item, dict) else getattr(item, name)


def get_rate(db, code: str, on_date: date) -> WasteType:
    """Return the waste type rate that is effective on the given date."""
    wt = (
        db.execute(
            select(WasteType)
            .where(
                WasteType.code == code,
                WasteType.effective_from <= on_date,
                or_(WasteType.effective_to.is_(None), WasteType.effective_to >= on_date),
            )
            .order_by(WasteType.effective_from.desc())
        )
        .scalars()
        .first()
    )
    if wt is None:
        raise ValueError(f"unknown waste type: {code}")
    return wt


def current_waste_types(db, on_date: date | None = None) -> list[WasteType]:
    on_date = on_date or date.today()
    codes = [c for (c,) in db.execute(select(WasteType.code).where(WasteType.active.is_(True)).distinct()).all()]
    out = []
    for code in sorted(codes):
        try:
            out.append(get_rate(db, code, on_date))
        except ValueError:
            continue
    return out


def compute_items(db, items, on_date: date) -> tuple[list[dict], int, float]:
    """points = sum(units x rate). units = bags x bag-size factor.

    Raises ValueError for unknown materials, bad bag sizes or bad counts.
    """
    if not items:
        raise ValueError("at least one material is required")
    if len(items) > 5:
        raise ValueError("at most 5 materials per pickup")
    computed: list[dict] = []
    total_points = 0
    total_kg = 0.0
    for item in items:
        code = _item_field(item, "waste_type_code")
        bag_size = _item_field(item, "bag_size")
        bags = int(_item_field(item, "bags"))
        if bag_size not in BAG_SIZE_FACTOR:
            raise ValueError("invalid bag size")
        if bags < 1 or bags > 20:
            raise ValueError("bag count must be between 1 and 20")
        wt = get_rate(db, code, on_date)
        units = bags * BAG_SIZE_FACTOR[bag_size]
        points = int(round(units * wt.points_per_unit + 1e-9))
        kg = round(units * wt.estimated_kg_per_unit, 3)
        computed.append(
            {
                "waste_type_id": wt.id,
                "waste_type_code": wt.code,
                "waste_type_name": wt.name_en,
                "category": wt.category,
                "bag_size": bag_size,
                "bags": bags,
                "units": units,
                "rate": wt.points_per_unit,
                "estimated_kg": kg,
                "points": points,
            }
        )
        total_points += points
        total_kg += kg
    return computed, total_points, round(total_kg, 3)


def balance(db, household_id: str) -> int:
    return int(
        db.execute(
            select(func.coalesce(func.sum(PointsLedger.points), 0)).where(PointsLedger.household_id == household_id)
        ).scalar_one()
    )


def add_entry(db, household_id: str, entry_type: str, points: int, *, transaction_id=None,
              voucher_id=None, note=None, created_by=None) -> PointsLedger:
    entry = PointsLedger(
        household_id=household_id,
        entry_type=entry_type,
        points=int(points),
        transaction_id=transaction_id,
        voucher_id=voucher_id,
        note=note,
        created_by=created_by,
    )
    db.add(entry)
    db.flush()
    return entry
