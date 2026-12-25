"""Household endpoints: profile, pickups, codes, points, vouchers."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import geo, matching, points, security, serializers, vouchers, verification
from ..audit import audit
from ..constants import CANCELLABLE_STATES, COLOMBO, DAY_BLOCKING_STATES
from ..deps import get_db, require_roles
from ..models import Household, Partner, PickupRequest, QrSticker, Transaction, VerificationCode, utcnow
from ..schemas import (
    CodeOut,
    HouseholdUpdateIn,
    LedgerEntryOut,
    PickupRequestIn,
    VoucherCreateIn,
    VoucherOut,
    WasteTypeOut,
)
from ..security import Principal

router = APIRouter()


def _household(db: Session, principal: Principal) -> Household:
    household = db.get(Household, principal.user_id)
    if household is None:
        raise HTTPException(404, "Household not found.")
    return household


def _own_request(db: Session, household: Household, request_id: str) -> PickupRequest:
    req = db.get(PickupRequest, request_id)
    if req is None or req.household_id != household.id:
        raise HTTPException(404, "Request not found.")
    return req


@router.get("/waste-types", response_model=list[WasteTypeOut])
def waste_types(db: Session = Depends(get_db)):
    """Current rates (effective-dated). No personal data."""
    today = utcnow().astimezone(COLOMBO).date()
    return [
        WasteTypeOut(
            code=wt.code,
            name=wt.name_en,
            category=wt.category,
            unit_label=wt.unit_label,
            points_per_unit=wt.points_per_unit,
            estimated_kg_per_unit=wt.estimated_kg_per_unit,
            effective_from=wt.effective_from,
        )
        for wt in points.current_waste_types(db, today)
    ]


@router.get("/household/me")
def household_me(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    household = _household(db, principal)
    sticker = (
        db.execute(select(QrSticker).where(QrSticker.household_id == household.id, QrSticker.status == "active"))
        .scalars()
        .first()
    )
    today = utcnow().astimezone(COLOMBO).date()
    recent = (
        db.execute(
            select(PickupRequest)
            .where(PickupRequest.household_id == household.id)
            .order_by(PickupRequest.requested_at.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    today_req = next((r for r in recent if r.local_date == today), None)
    return {
        "id": household.id,
        "sticker_id": sticker.code if sticker else None,
        "language": household.language,
        "district": household.district,
        "ward": household.ward,
        "points_balance": points.balance(db, household.id),
        "today_request": serializers.request_dict(db, today_req) if today_req is not None else None,
        "recent_requests": [serializers.request_dict(db, r) for r in recent[:3]],
        "created_at": household.created_at.isoformat(),
    }


@router.patch("/household/me")
def update_household(body: HouseholdUpdateIn, db: Session = Depends(get_db),
                     principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    household = _household(db, principal)
    if body.language is not None:
        household.language = body.language
    if body.ward is not None:
        household.ward = body.ward.strip()[:60] or "Unspecified"
    if body.lat is not None and body.lng is not None:
        household.lat = body.lat
        household.lng = body.lng
        household.district = geo.infer_district(body.lat, body.lng)
    db.commit()
    return {"id": household.id, "language": household.language, "district": household.district, "ward": household.ward}


@router.post("/household/requests")
def create_request(body: PickupRequestIn, db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    household = _household(db, principal)
    now = utcnow()
    today = now.astimezone(COLOMBO).date()
    items = [item.model_dump() for item in body.items]
    try:
        points.compute_items(db, items, today)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    existing = (
        db.execute(
            select(PickupRequest).where(
                PickupRequest.household_id == household.id,
                PickupRequest.local_date == today,
                PickupRequest.status.in_(DAY_BLOCKING_STATES),
            )
        )
        .scalars()
        .first()
    )
    if existing is not None:
        raise HTTPException(409, "You already have a pickup request today. You can request again tomorrow.")
    req = PickupRequest(
        household_id=household.id,
        status="requested",
        local_date=today,
        requested_at=now,
        items=items,
        lat=household.lat,
        lng=household.lng,
        area_district=household.district,
        area_ward=household.ward,
    )
    db.add(req)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You already have a pickup request today. You can request again tomorrow.")
    matching.offer_next(db, req, now)
    audit(db, "household", household.id, "request.created", "pickup_request", req.id, {"status": req.status})
    db.commit()
    db.refresh(req)
    return serializers.request_dict(db, req)


@router.get("/household/requests")
def list_requests(db: Session = Depends(get_db),
                  principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    household = _household(db, principal)
    rows = (
        db.execute(
            select(PickupRequest)
            .where(PickupRequest.household_id == household.id)
            .order_by(PickupRequest.requested_at.desc())
            .limit(30)
        )
        .scalars()
        .all()
    )
    return {"requests": [serializers.request_dict(db, r) for r in rows]}


@router.get("/household/requests/{request_id}")
def get_request(request_id: str, db: Session = Depends(get_db),
                principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    household = _household(db, principal)
    req = _own_request(db, household, request_id)
    data = serializers.request_dict(db, req)
    tx = (
        db.execute(select(Transaction).where(Transaction.request_id == req.id).order_by(Transaction.created_at.desc()))
        .scalars()
        .first()
    )
    if tx is not None:
        data["verification"] = {"status": tx.status, "reason": tx.reason, "reasons": [f["rule"] for f in (tx.fraud_reasons or [])],
                                "points": tx.points_awarded, "captured_at": serializers.iso(tx.captured_at)}
    return data


@router.post("/household/requests/{request_id}/cancel")
def cancel_request(request_id: str, db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    household = _household(db, principal)
    req = _own_request(db, household, request_id)
    if req.status not in CANCELLABLE_STATES:
        raise HTTPException(409, "This pickup can no longer be cancelled.")
    now = utcnow()
    req.status = "cancelled"
    req.cancelled_at = now
    req.offer_expires_at = None
    codes = (
        db.execute(
            select(VerificationCode).where(VerificationCode.request_id == req.id,
                                           VerificationCode.invalidated_at.is_(None), VerificationCode.used_at.is_(None))
        )
        .scalars()
        .all()
    )
    for code in codes:
        code.invalidated_at = now
    audit(db, "household", household.id, "request.cancelled", "pickup_request", req.id)
    db.commit()
    db.refresh(req)
    return serializers.request_dict(db, req)


@router.post("/household/requests/{request_id}/code", response_model=CodeOut)
def issue_code(request_id: str, db: Session = Depends(get_db),
               principal: Principal = Depends(require_roles("household"))):
    """Tap 'Collector is here': issue a 15-minute single-use QR + PIN for the assigned collector."""
    household = _household(db, principal)
    req = _own_request(db, household, request_id)
    try:
        result = verification.issue_code(db, req, household)
    except verification.VerificationError as exc:
        db.rollback()
        raise HTTPException(exc.status, exc.message)
    db.commit()
    return result


@router.get("/household/points")
def household_points(db: Session = Depends(get_db),
                     principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    household = _household(db, principal)
    entries = (
        db.execute(
            select(points.PointsLedger)
            .where(points.PointsLedger.household_id == household.id)
            .order_by(points.PointsLedger.created_at.desc())
            .limit(100)
        )
        .scalars()
        .all()
    )
    return {
        "balance": points.balance(db, household.id),
        "entries": [LedgerEntryOut(
            id=e.id, entry_type=e.entry_type, points=e.points, note=e.note, created_at=e.created_at,
            voucher_id=e.voucher_id, transaction_id=e.transaction_id).model_dump() for e in entries],
    }


@router.get("/household/partners")
def list_partners(db: Session = Depends(get_db),
                  principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    rows = db.execute(select(Partner).where(Partner.active.is_(True)).order_by(Partner.name)).scalars().all()
    return {"partners": [{"id": p.id, "name": p.name, "district": p.district, "address": p.address} for p in rows]}


@router.get("/household/vouchers")
def list_vouchers(db: Session = Depends(get_db),
                  principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    household = _household(db, principal)
    rows = (
        db.execute(
            select(vouchers.Voucher)
            .where(vouchers.Voucher.household_id == household.id)
            .order_by(vouchers.Voucher.created_at.desc())
            .limit(30)
        )
        .scalars()
        .all()
    )
    return {"balance": points.balance(db, household.id), "vouchers": [serializers.voucher_dict(db, v) for v in rows]}


@router.post("/household/vouchers", response_model=VoucherOut)
def create_household_voucher(body: VoucherCreateIn, db: Session = Depends(get_db),
                             principal: Principal = Depends(require_roles("household"))):
    household = _household(db, principal)
    try:
        voucher = vouchers.create_voucher(db, household.id, body.partner_id, body.points_cost, actor="household")
    except vouchers.VoucherError as exc:
        db.rollback()
        raise HTTPException(exc.status, exc.message)
    db.commit()
    return serializers.voucher_dict(db, voucher)


@router.get("/household/redeem-presets")
def redeem_presets(db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("household"))) -> dict[str, Any]:
    from ..settings_service import get_settings

    s = get_settings(db)
    return {"presets": s["voucher_presets"], "points_value_lkr": s["points_value_lkr"],
            "voucher_expiry_days": s["voucher_expiry_days"]}
