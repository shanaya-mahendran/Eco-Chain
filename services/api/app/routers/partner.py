"""Partner store endpoints: check and redeem vouchers, view settlements."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import serializers, vouchers
from ..deps import get_db, require_roles
from ..models import Partner, Settlement, StaffUser, Voucher
from ..schemas import VoucherCodeIn, VoucherRedeemOut
from ..security import Principal

router = APIRouter()


def _staff(db: Session, principal: Principal) -> StaffUser:
    staff = db.get(StaffUser, principal.staff_id or "")
    if staff is None:
        raise HTTPException(401, "Staff account not found.")
    return staff


@router.get("/partner/me")
def partner_me(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("partner"))) -> dict[str, Any]:
    partner = db.get(Partner, principal.user_id)
    if partner is None:
        raise HTTPException(404, "Partner store not found.")
    return {"id": partner.id, "name": partner.name, "district": partner.district, "address": partner.address}


@router.post("/partner/vouchers/lookup")
def lookup_voucher(body: VoucherCodeIn, db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("partner"))) -> dict[str, Any]:
    code = body.code.strip().upper()
    voucher = db.execute(select(Voucher).where(Voucher.code == code)).scalars().first()
    if voucher is None or voucher.partner_id != principal.user_id:
        raise HTTPException(404, "No voucher with this code for your store.")
    return serializers.voucher_dict(db, voucher)


@router.post("/partner/vouchers/redeem", response_model=VoucherRedeemOut)
def redeem_voucher(body: VoucherCodeIn, db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("partner"))):
    staff = _staff(db, principal)
    try:
        result = vouchers.redeem_voucher(db, body.code, staff)
    except vouchers.VoucherError as exc:
        db.commit()  # keep an expiry update if one happened
        raise HTTPException(exc.status, exc.message)
    db.commit()
    return result


@router.get("/partner/settlements")
def partner_settlements(db: Session = Depends(get_db),
                        principal: Principal = Depends(require_roles("partner"))) -> dict[str, Any]:
    rows = (
        db.execute(select(Settlement).where(Settlement.partner_id == principal.user_id).order_by(Settlement.period_start.desc()))
        .scalars()
        .all()
    )
    return {
        "settlements": [
            {"id": s.id, "period_start": s.period_start.isoformat(), "period_end": s.period_end.isoformat(),
             "total_amount_lkr": round(float(s.total_amount or 0.0), 2), "status": s.status,
             "created_at": serializers.iso(s.created_at), "paid_at": serializers.iso(s.paid_at)}
            for s in rows
        ]
    }
