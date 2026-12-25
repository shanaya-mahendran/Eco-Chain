"""Response shaping helpers shared by routers."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from .models import Collector, Commission, Partner, QrSticker, ScrapYard, Sale, Transaction, Voucher, WasteType
from .settings_service import get_settings


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def request_dict(db, req, for_collector: bool = False) -> dict:
    collector = db.get(Collector, req.assigned_collector_id) if req.assigned_collector_id else None
    sticker_code = (
        db.execute(
            select(QrSticker.code).where(QrSticker.household_id == req.household_id, QrSticker.status == "active")
        )
        .scalars()
        .first()
    )
    data = {
        "id": req.id,
        "status": req.status,
        "local_date": req.local_date.isoformat(),
        "requested_at": iso(req.requested_at),
        "items": req.items,
        "area": {"district": req.area_district, "ward": req.area_ward},
        "offered_at": iso(req.offered_at),
        "offer_expires_at": iso(req.offer_expires_at),
        "accepted_at": iso(req.accepted_at),
        "code_issued_at": iso(req.code_issued_at),
        "verified_at": iso(req.verified_at),
        "completed_at": iso(req.completed_at),
        "cancelled_at": iso(req.cancelled_at),
        "expired_at": iso(req.expired_at),
        "reject_reason": req.reject_reason,
        "assigned_collector": (
            {
                "id": collector.id,
                "display_name": collector.display_name,
                "vehicle_type": collector.vehicle_type,
                "capacity_kg": collector.capacity_kg,
            }
            if collector is not None
            else None
        ),
    }
    if for_collector:
        data["lat"] = req.lat
        data["lng"] = req.lng
        data["household_ref"] = ("Sticker " + sticker_code[-4:]) if sticker_code else "Household"
    if req.status == "credited":
        tx = (
            db.execute(select(Transaction).where(Transaction.request_id == req.id, Transaction.status == "credited"))
            .scalars()
            .first()
        )
        data["points_awarded"] = tx.points_awarded if tx is not None else 0
    return data


def voucher_dict(db, voucher: Voucher) -> dict:
    s = get_settings(db)
    partner = db.get(Partner, voucher.partner_id)
    return {
        "id": voucher.id,
        "code": voucher.code,
        "partner_id": voucher.partner_id,
        "partner_name": partner.name if partner is not None else None,
        "points_cost": voucher.points_cost,
        "value_lkr": round(voucher.points_cost * float(s["points_value_lkr"]), 2),
        "status": voucher.status,
        "created_at": voucher.created_at.isoformat(),
        "expires_at": voucher.expires_at.isoformat(),
        "redeemed_at": iso(voucher.redeemed_at),
    }


def sale_dict(db, sale: Sale) -> dict:
    yard = db.get(ScrapYard, sale.yard_id)
    wt = db.get(WasteType, sale.waste_type_id)
    commission = db.execute(select(Commission).where(Commission.sale_id == sale.id)).scalars().first()
    collector = db.get(Collector, sale.collector_id)
    return {
        "id": sale.id,
        "status": sale.status,
        "yard_id": sale.yard_id,
        "yard_name": yard.name if yard is not None else None,
        "waste_type_code": wt.code if wt is not None else None,
        "material_name": wt.name_en if wt is not None else None,
        "collector_id": sale.collector_id,
        "collector_name": collector.display_name if collector is not None else None,
        "estimated_kg": sale.estimated_kg,
        "weight_kg": sale.weight_kg,
        "price_per_kg": sale.price_per_kg,
        "value_lkr": sale.value,
        "commission_rate": commission.rate if commission is not None else None,
        "commission_lkr": commission.amount if commission is not None else None,
        "net_lkr": round((sale.value or 0.0) - (commission.amount if commission is not None else 0.0), 2)
        if sale.value is not None and commission is not None
        else None,
        "note": sale.note,
        "dispute_reason": sale.dispute_reason,
        "created_at": iso(sale.created_at),
        "confirmed_at": iso(sale.confirmed_at),
    }
