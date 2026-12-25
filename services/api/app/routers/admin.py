"""Admin endpoints: onboarding, rate changes, review queue, settings, stickers, settlements, audit."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import matching, points, sales, security, serializers
from ..audit import audit
from ..constants import COLOMBO
from ..deps import get_db, require_roles
from ..models import (
    AuditLog,
    Collector,
    Commission,
    FraudFlag,
    Household,
    Partner,
    PickupRequest,
    PointsLedger,
    QrSticker,
    Sale,
    ScrapYard,
    Settlement,
    StaffUser,
    Transaction,
    TransactionItem,
    VerificationCode,
    Voucher,
    WasteType,
    utcnow,
)
from ..schemas import (
    AdminDecisionIn,
    CollectorCreateIn,
    CollectorUpdateIn,
    RateCreateIn,
    ResolveIn,
    SettingsUpdateIn,
    StickersGenerateIn,
)
from ..security import Principal
from ..settings_service import get_settings, set_setting

router = APIRouter()

SETTING_RULES: dict[str, tuple] = {
    "matching_radius_m": ("float", 200.0, 50000.0),
    "radius_widen_factor": ("float", 1.0, 5.0),
    "require_same_district": ("bool", None, None),
    "offer_timeout_minutes": ("float", 0.25, 120.0),
    "code_ttl_minutes": ("float", 1.0, 60.0),
    "pin_max_attempts": ("int", 1, 10),
    "verify_max_distance_m": ("float", 20.0, 2000.0),
    "sticker_max_distance_m": ("float", 20.0, 2000.0),
    "sync_gap_max_hours": ("float", 1.0, 24.0),
    "clock_drift_max_minutes": ("float", 5.0, 240.0),
    "volume_max_units": ("float", 1.0, 200.0),
    "impossible_travel_kmh": ("float", 20.0, 200.0),
    "repeated_pair_window_days": ("int", 1, 30),
    "repeated_pair_max": ("int", 1, 20),
    "commission_rate": ("float", 0.02, 0.05),
    "price_change_alert_pct": ("float", 0.05, 1.0),
    "suppression_min_households": ("int", 2, 50),
    "points_value_lkr": ("float", 1.0, 10.0),
    "voucher_presets": ("presets", None, None),
    "voucher_expiry_days": ("int", 1, 365),
    "route_max_zones": ("int", 1, 3),
    "redemption_pin_max_attempts": ("int", 1, 10),
    "redemption_pin_lock_minutes": ("int", 1, 120),
}


def _validate_setting(key: str, value: Any) -> Any:
    if key not in SETTING_RULES:
        raise HTTPException(422, f"Unknown setting: {key}")
    kind, low, high = SETTING_RULES[key]
    if kind == "bool":
        if not isinstance(value, bool):
            raise HTTPException(422, f"{key} must be true or false")
        return value
    if kind == "presets":
        if not isinstance(value, list) or not value or len(value) > 6:
            raise HTTPException(422, "voucher_presets must be 1 to 6 numbers")
        out = []
        for v in value:
            if not isinstance(v, (int, float)) or int(v) != v or v < 1 or v > 100000:
                raise HTTPException(422, "voucher_presets must be whole numbers between 1 and 100000")
            out.append(int(v))
        return sorted(set(out))
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise HTTPException(422, f"{key} must be a number")
    if number < low or number > high:
        raise HTTPException(422, f"{key} must be between {low} and {high}")
    return int(number) if kind == "int" else number


def _collector_out(c: Collector) -> dict[str, Any]:
    return {
        "id": c.id, "username": c.username, "display_name": c.display_name, "vehicle_type": c.vehicle_type,
        "capacity_kg": c.capacity_kg, "district": c.district, "lat": c.lat, "lng": c.lng,
        "active": c.active, "available": c.available, "created_at": serializers.iso(c.created_at),
    }


@router.get("/admin/overview")
def overview(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    today = utcnow().astimezone(COLOMBO).date()
    start_today = utcnow().astimezone(COLOMBO).replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "households": db.execute(select(func.count()).select_from(Household)).scalar_one(),
        "stickers_unused": db.execute(select(func.count()).select_from(QrSticker).where(QrSticker.status == "unused")).scalar_one(),
        "collectors_active": db.execute(select(func.count()).select_from(Collector).where(Collector.active.is_(True))).scalar_one(),
        "collectors_available": db.execute(select(func.count()).select_from(Collector).where(Collector.active.is_(True), Collector.available.is_(True))).scalar_one(),
        "requests_today": db.execute(select(func.count()).select_from(PickupRequest).where(PickupRequest.local_date == today)).scalar_one(),
        "credited_pickups": db.execute(select(func.count()).select_from(Transaction).where(Transaction.status == "credited")).scalar_one(),
        "held_for_review": db.execute(select(func.count()).select_from(Transaction).where(Transaction.status == "held")).scalar_one(),
        "credited_today": db.execute(select(func.count()).select_from(Transaction).where(Transaction.status == "credited", Transaction.captured_at >= start_today)).scalar_one(),
        "yards": db.execute(select(func.count()).select_from(ScrapYard)).scalar_one(),
        "pending_sales": db.execute(select(func.count()).select_from(Sale).where(Sale.status == "pending")).scalar_one(),
        "disputed_sales": db.execute(select(func.count()).select_from(Sale).where(Sale.status == "disputed")).scalar_one(),
        "active_vouchers": db.execute(select(func.count()).select_from(Voucher).where(Voucher.status == "active")).scalar_one(),
    }


@router.get("/admin/review")
def review_queue(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    rows = (
        db.execute(select(Transaction).where(Transaction.status == "held").order_by(Transaction.captured_at.desc()))
        .scalars()
        .all()
    )
    out = []
    for tx in rows:
        household = db.get(Household, tx.household_id)
        collector = db.get(Collector, tx.collector_id)
        req = db.get(PickupRequest, tx.request_id) if tx.request_id else None
        items = db.execute(select(TransactionItem).where(TransactionItem.transaction_id == tx.id)).scalars().all()
        out.append({
            "id": tx.id,
            "method": tx.method,
            "status": tx.status,
            "captured_at": serializers.iso(tx.captured_at),
            "received_at": serializers.iso(tx.received_at),
            "distance_m": tx.distance_m,
            "fraud_reasons": tx.fraud_reasons,
            "collector_id": tx.collector_id,
            "collector_name": collector.display_name if collector else None,
            "district": household.district if household else None,
            "ward": household.ward if household else None,
            "request_id": tx.request_id,
            "request_status": req.status if req else None,
            "items": [{"waste_type_id": i.waste_type_id, "bag_size": i.bag_size, "bags": i.bags,
                       "estimated_kg": i.estimated_kg, "points": i.points} for i in items],
            "potential_points": sum(i.points for i in items),
        })
    return {"held": out}


@router.post("/admin/review/{transaction_id}")
def review_decision(transaction_id: str, body: AdminDecisionIn, db: Session = Depends(get_db),
                    principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    tx = db.get(Transaction, transaction_id)
    if tx is None:
        raise HTTPException(404, "Record not found.")
    if tx.status != "held":
        raise HTTPException(409, "This record is not waiting for review.")
    now = utcnow()
    items = db.execute(select(TransactionItem).where(TransactionItem.transaction_id == tx.id)).scalars().all()
    req = db.get(PickupRequest, tx.request_id) if tx.request_id else None
    flags = db.execute(select(FraudFlag).where(FraudFlag.transaction_id == tx.id)).scalars().all()
    outcome = "released" if body.decision == "release" else "rejected"
    for flag in flags:
        flag.resolved_at = now
        flag.resolved_by = principal.staff_id
        flag.outcome = outcome
    tx.reviewed_by = principal.staff_id
    tx.reviewed_at = now
    tx.review_note = body.note
    if body.decision == "release":
        total = sum(i.points for i in items)
        tx.status = "credited"
        tx.points_awarded = total
        if req is not None and req.status == "held":
            req.status = "credited"
            req.completed_at = now
        db.flush()
        points.add_entry(db, tx.household_id, "credit", total, transaction_id=tx.id,
                         note="Pickup released after review", created_by=f"admin:{principal.staff_id}")
        audit(db, "admin", principal.staff_id, "review.released", "transaction", tx.id,
              {"points": total, "note": body.note})
        from .. import notifications
        notifications.notify(db, "household", tx.household_id, "Points credited", f"You earned {total} points after review.")
    else:
        tx.status = "rejected"
        tx.reason = "admin_rejected"
        tx.points_awarded = 0
        if req is not None and req.status == "held":
            req.status = "rejected"
            req.reject_reason = "admin_rejected"
        audit(db, "admin", principal.staff_id, "review.rejected", "transaction", tx.id, {"note": body.note})
    db.commit()
    return {"transaction_id": tx.id, "status": tx.status, "points_awarded": tx.points_awarded,
            "household_balance": points.balance(db, tx.household_id)}


@router.get("/admin/collectors")
def list_collectors(db: Session = Depends(get_db),
                    principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    rows = db.execute(select(Collector).order_by(Collector.created_at.desc())).scalars().all()
    return {"collectors": [_collector_out(c) for c in rows]}


@router.post("/admin/collectors")
def create_collector(body: CollectorCreateIn, db: Session = Depends(get_db),
                     principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    username = body.username.strip().lower()
    if db.execute(select(Collector.id).where(Collector.username == username)).first() is not None:
        raise HTTPException(409, "That username already exists.")
    collector = Collector(
        username=username,
        email=f"{username}@collector.eco.local",
        password_hash=security.hash_secret(body.password),
        display_name=body.display_name.strip(),
        vehicle_type=body.vehicle_type,
        capacity_kg=body.capacity_kg,
        district=body.district,
        lat=body.lat,
        lng=body.lng,
        active=True,
        available=False,
    )
    db.add(collector)
    db.flush()
    audit(db, "admin", principal.staff_id, "collector.created", "collector", collector.id,
          {"username": username, "district": body.district})
    db.commit()
    return _collector_out(collector)


@router.patch("/admin/collectors/{collector_id}")
def update_collector(collector_id: str, body: CollectorUpdateIn, db: Session = Depends(get_db),
                     principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    collector = db.get(Collector, collector_id)
    if collector is None:
        raise HTTPException(404, "Collector not found.")
    changes = body.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if value is not None:
            setattr(collector, key, value)
    collector.updated_at = utcnow()
    audit(db, "admin", principal.staff_id, "collector.updated", "collector", collector.id, changes)
    db.commit()
    return _collector_out(collector)


@router.get("/admin/waste-types")
def admin_waste_types(db: Session = Depends(get_db),
                      principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    rows = db.execute(select(WasteType).order_by(WasteType.code, WasteType.effective_from.desc())).scalars().all()
    return {"waste_types": [
        {"id": w.id, "code": w.code, "category": w.category, "name": w.name_en, "unit_label": w.unit_label,
         "estimated_kg_per_unit": w.estimated_kg_per_unit, "points_per_unit": w.points_per_unit,
         "effective_from": w.effective_from.isoformat(), "effective_to": w.effective_to.isoformat() if w.effective_to else None,
         "active": w.active}
        for w in rows
    ]}


@router.post("/admin/waste-types/rates")
def create_rate(body: RateCreateIn, db: Session = Depends(get_db),
                principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    """Add a new effective-dated rate. Past records keep the rate they were credited with."""
    latest = (
        db.execute(select(WasteType).where(WasteType.code == body.waste_type_code).order_by(WasteType.effective_from.desc()))
        .scalars()
        .first()
    )
    if latest is None:
        raise HTTPException(404, "Unknown waste type code.")
    if body.effective_from <= latest.effective_from:
        raise HTTPException(409, f"The new rate must start after {latest.effective_from.isoformat()}.")
    previous_end = body.effective_from - timedelta(days=1)
    latest.effective_to = previous_end
    new_row = WasteType(
        code=latest.code,
        category=latest.category,
        name_en=latest.name_en,
        unit_label=latest.unit_label,
        estimated_kg_per_unit=body.estimated_kg_per_unit if body.estimated_kg_per_unit is not None else latest.estimated_kg_per_unit,
        points_per_unit=body.points_per_unit,
        effective_from=body.effective_from,
        effective_to=None,
        active=True,
    )
    db.add(new_row)
    audit(db, "admin", principal.staff_id, "rate.created", "waste_type", new_row.code,
          {"points_per_unit": body.points_per_unit, "effective_from": body.effective_from.isoformat(),
           "previous_points_per_unit": latest.points_per_unit})
    db.commit()
    return {"code": new_row.code, "points_per_unit": new_row.points_per_unit,
            "estimated_kg_per_unit": new_row.estimated_kg_per_unit,
            "effective_from": new_row.effective_from.isoformat(),
            "previous_effective_to": previous_end.isoformat()}


@router.get("/admin/settings")
def get_admin_settings(db: Session = Depends(get_db),
                       principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    return {"settings": get_settings(db)}


@router.patch("/admin/settings")
def update_settings(body: SettingsUpdateIn, db: Session = Depends(get_db),
                    principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    cleaned = {k: _validate_setting(k, v) for k, v in body.values.items()}
    for key, value in cleaned.items():
        set_setting(db, key, value, by=principal.staff_id)
    audit(db, "admin", principal.staff_id, "settings.updated", "settings", None, cleaned)
    db.commit()
    return {"settings": get_settings(db)}


@router.post("/admin/stickers/generate")
def generate_stickers(body: StickersGenerateIn, db: Session = Depends(get_db),
                      principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    codes = []
    for _ in range(body.count):
        code = security.gen_sticker_code()
        while db.execute(select(QrSticker.id).where(QrSticker.code == code)).first() is not None:
            code = security.gen_sticker_code()
        db.add(QrSticker(code=code, status="unused"))
        codes.append(code)
    audit(db, "admin", principal.staff_id, "stickers.generated", "qr_sticker", None, {"count": body.count})
    db.commit()
    return {"codes": codes}


@router.get("/admin/stickers")
def list_stickers(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("admin")),
                  status: str | None = Query(default=None)) -> dict[str, Any]:
    query = select(QrSticker).order_by(QrSticker.created_at.desc()).limit(500)
    if status:
        query = query.where(QrSticker.status == status)
    rows = db.execute(query).scalars().all()
    return {"stickers": [
        {"code": s.code, "status": s.status, "activated_at": serializers.iso(s.activated_at),
         "created_at": serializers.iso(s.created_at)} for s in rows
    ]}


@router.post("/admin/stickers/{code}/revoke")
def revoke_sticker(code: str, db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    sticker = db.execute(select(QrSticker).where(QrSticker.code == code.strip().upper())).scalars().first()
    if sticker is None:
        raise HTTPException(404, "Sticker not found.")
    sticker.status = "revoked"
    audit(db, "admin", principal.staff_id, "sticker.revoked", "qr_sticker", sticker.id, {"code": sticker.code})
    db.commit()
    return {"code": sticker.code, "status": sticker.status}


@router.get("/admin/sales")
def list_admin_sales(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("admin")),
                     status: str | None = Query(default=None)) -> dict[str, Any]:
    """Sales for admin review, optionally filtered by status (for example disputed)."""
    query = select(Sale).order_by(Sale.created_at.desc()).limit(200)
    if status:
        query = query.where(Sale.status == status)
    rows = db.execute(query).scalars().all()
    return {"sales": [serializers.sale_dict(db, s) for s in rows]}


@router.post("/admin/sales/{sale_id}/resolve")
def resolve_sale(sale_id: str, body: ResolveIn, db: Session = Depends(get_db),
                 principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    sale = db.get(Sale, sale_id)
    if sale is None:
        raise HTTPException(404, "Sale not found.")
    admin_user = db.get(StaffUser, principal.staff_id)
    try:
        sales.admin_resolve_dispute(db, sale, body.weight_kg, admin_user, body.note)
    except sales.MarketError as exc:
        db.rollback()
        raise HTTPException(exc.status, exc.message)
    db.commit()
    return serializers.sale_dict(db, sale)


@router.get("/admin/settlements")
def list_settlements(db: Session = Depends(get_db),
                     principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    rows = db.execute(select(Settlement).order_by(Settlement.period_start.desc())).scalars().all()
    partners = {p.id: p.name for p in db.execute(select(Partner)).scalars().all()}
    return {"settlements": [
        {"id": s.id, "partner_id": s.partner_id, "partner_name": partners.get(s.partner_id),
         "period_start": s.period_start.isoformat(), "period_end": s.period_end.isoformat(),
         "total_amount_lkr": round(float(s.total_amount or 0.0), 2), "status": s.status,
         "created_at": serializers.iso(s.created_at), "paid_at": serializers.iso(s.paid_at)}
        for s in rows
    ]}


@router.post("/admin/settlements/{settlement_id}/pay")
def mark_settlement_paid(settlement_id: str, db: Session = Depends(get_db),
                         principal: Principal = Depends(require_roles("admin"))) -> dict[str, Any]:
    settlement = db.get(Settlement, settlement_id)
    if settlement is None:
        raise HTTPException(404, "Settlement not found.")
    if settlement.status == "paid":
        raise HTTPException(409, "This settlement is already marked paid.")
    settlement.status = "paid"
    settlement.paid_at = utcnow()
    audit(db, "admin", principal.staff_id, "settlement.paid", "settlement", settlement.id,
          {"partner_id": settlement.partner_id, "amount_lkr": settlement.total_amount})
    db.commit()
    return {"id": settlement.id, "status": settlement.status, "paid_at": serializers.iso(settlement.paid_at)}


@router.get("/admin/audit")
def audit_trail(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("admin")),
                limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
    rows = db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).scalars().all()
    return {"entries": [
        {"id": a.id, "actor_type": a.actor_type, "actor_id": a.actor_id, "action": a.action,
         "entity_type": a.entity_type, "entity_id": a.entity_id, "detail": a.detail,
         "created_at": serializers.iso(a.created_at)} for a in rows
    ]}
