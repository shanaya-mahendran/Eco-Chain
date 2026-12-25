"""Kiosk view for households without a smartphone: sticker ID + redemption PIN.

The redemption PIN protects points if a printed sticker is photographed. Accounts lock for a
while after repeated wrong PINs.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import points, security, serializers, vouchers
from ..constants import COLOMBO
from ..db import set_context, set_sticker_code
from ..deps import get_db
from ..models import Household, Partner, QrSticker, Voucher, utcnow
from ..schemas import KioskLoginIn, KioskVoucherIn
from ..security import PUBLIC_PRINCIPAL, Principal
from ..settings_service import get_settings

router = APIRouter()


def _verify_kiosk_pin(db: Session, sticker_id: str, pin: str) -> tuple[QrSticker, Household]:
    now = utcnow()
    s = get_settings(db)
    presented = sticker_id.strip().upper()
    set_context(db, PUBLIC_PRINCIPAL)
    set_sticker_code(db, presented)
    sticker = db.execute(select(QrSticker).where(QrSticker.code == presented)).scalars().first()
    if sticker is None or sticker.status != "active" or not sticker.household_id:
        raise HTTPException(404, "Sticker is not active.")
    household = db.get(Household, sticker.household_id)
    if household is None or household.status != "active":
        raise HTTPException(404, "Sticker is not active.")
    if household.pin_locked_until is not None and household.pin_locked_until > now:
        raise HTTPException(429, "Too many wrong PINs. Try again later.")
    if not security.verify_secret(pin, household.redemption_pin_hash):
        # The pin counter is a household property; update it as the system actor so the
        # public_flow role keeps read-only access to the one presented sticker's household.
        from ..security import SYSTEM_PRINCIPAL as _SYSTEM
        set_context(db, _SYSTEM)
        household.pin_failures = int(household.pin_failures or 0) + 1
        if household.pin_failures >= int(s["redemption_pin_max_attempts"]):
            household.pin_locked_until = now + timedelta(minutes=int(s["redemption_pin_lock_minutes"]))
            household.pin_failures = 0
        db.commit()
        raise HTTPException(401, "Wrong PIN.")
    if household.pin_failures:
        household.pin_failures = 0
        db.flush()
    set_context(db, Principal(role="kiosk", user_id=household.id))
    return sticker, household


@router.post("/kiosk/balance")
def kiosk_balance(body: KioskLoginIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    sticker, household = _verify_kiosk_pin(db, body.sticker_id, body.redemption_pin)
    s = get_settings(db)
    active = (
        db.execute(select(Voucher).where(Voucher.household_id == household.id, Voucher.status == "active"))
        .scalars()
        .all()
    )
    partners = db.execute(select(Partner).where(Partner.active.is_(True)).order_by(Partner.name)).scalars().all()
    balance = points.balance(db, household.id)
    db.commit()
    today = utcnow().astimezone(COLOMBO).date()
    presets = [int(p) for p in (s["voucher_presets"] or [])]
    return {
        "sticker_id": sticker.code,
        "language": household.language,
        "points_balance": balance,
        "active_vouchers": [serializers.voucher_dict(db, v) for v in active],
        "partners": [{"id": p.id, "name": p.name, "district": p.district} for p in partners],
        "redeem_presets": [{"points": p, "value_lkr": round(p * float(s["points_value_lkr"]), 2)} for p in presets if p <= balance],
        "today": today.isoformat(),
    }


@router.post("/kiosk/vouchers")
def kiosk_voucher(body: KioskVoucherIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    _, household = _verify_kiosk_pin(db, body.sticker_id, body.redemption_pin)
    try:
        voucher = vouchers.create_voucher(db, household.id, body.partner_id, body.points_cost, actor="kiosk")
    except vouchers.VoucherError as exc:
        db.rollback()
        raise HTTPException(exc.status, exc.message)
    db.commit()
    data = serializers.voucher_dict(db, voucher)
    data["points_balance"] = points.balance(db, household.id)
    return data
