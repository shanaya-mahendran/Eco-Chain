"""Activation, sign-in and public keys."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import geo, security
from ..audit import audit
from ..db import set_context, set_sticker_code
from ..deps import get_db
from ..models import Collector, Household, QrSticker, StaffUser, utcnow
from ..schemas import ActivationOut, HouseholdLoginIn, LoginIn, StickerActivateIn, TokenOut
from ..security import PUBLIC_PRINCIPAL

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/keys/qr")
def qr_public_key() -> dict:
    """Public key (JWK) that the collector app uses to check pickup QR codes offline."""
    return security.public_jwk()


@router.post("/auth/sticker/activate", response_model=ActivationOut)
def activate_sticker(body: StickerActivateIn, db: Session = Depends(get_db)):
    set_context(db, PUBLIC_PRINCIPAL)
    code = body.sticker_id.strip().upper()
    set_sticker_code(db, code)
    sticker = db.execute(select(QrSticker).where(QrSticker.code == code)).scalars().first()
    if sticker is None:
        raise HTTPException(404, "Sticker not found. Check the ID and try again.")
    if sticker.status == "revoked":
        raise HTTPException(409, "This sticker was revoked. Ask for a new sticker.")
    if sticker.status != "unused" or sticker.household_id:
        raise HTTPException(409, "This sticker is already activated. Use your recovery code to restore access.")
    now = utcnow()
    recovery_code = security.gen_recovery_code()
    district = geo.infer_district(body.lat, body.lng)
    ward = (body.ward or "Unspecified").strip()[:60] or "Unspecified"
    household = Household(
        language=body.language,
        lat=body.lat,
        lng=body.lng,
        district=district,
        ward=ward,
        recovery_code_hash=security.hash_secret(recovery_code),
        redemption_pin_hash=security.hash_secret(body.redemption_pin),
        consent_at=now,
    )
    db.add(household)
    db.flush()
    sticker.household_id = household.id
    sticker.status = "active"
    sticker.activated_at = now
    db.flush()
    audit(db, "household", household.id, "sticker.activated", "qr_sticker", sticker.id, {"district": district})
    token, expires = security.create_token(household.id, "household")
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires,
        "role": "household",
        "display_name": None,
        "household_id": household.id,
        "sticker_id": sticker.code,
        "recovery_code": recovery_code,
    }


@router.post("/auth/household/login", response_model=TokenOut)
def household_login(body: HouseholdLoginIn, db: Session = Depends(get_db)):
    """Restore access on a device with the sticker ID and the recovery code given at activation."""
    set_context(db, PUBLIC_PRINCIPAL)
    code = body.sticker_id.strip().upper()
    set_sticker_code(db, code)
    sticker = db.execute(select(QrSticker).where(QrSticker.code == code)).scalars().first()
    if sticker is None or sticker.status != "active" or not sticker.household_id:
        raise HTTPException(401, "Sticker is not active.")
    household = db.get(Household, sticker.household_id)
    if household is None or not security.verify_secret(body.recovery_code.strip().upper(), household.recovery_code_hash):
        raise HTTPException(401, "Sticker ID or recovery code is not correct.")
    if household.status != "active":
        raise HTTPException(403, "This household is not active.")
    token, expires = security.create_token(household.id, "household")
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires,
        "role": "household",
        "display_name": None,
        "household_id": household.id,
        "sticker_id": sticker.code,
    }


@router.post("/auth/collector/login", response_model=TokenOut)
def collector_login(body: LoginIn, db: Session = Depends(get_db)):
    set_context(db, PUBLIC_PRINCIPAL)
    collector = (
        db.execute(select(Collector).where(Collector.username == body.username.strip().lower())).scalars().first()
    )
    if collector is None or not collector.active or not security.verify_secret(body.password, collector.password_hash):
        raise HTTPException(401, "Username or password is not correct.")
    token, expires = security.create_token(collector.id, "collector")
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires,
        "role": "collector",
        "display_name": collector.display_name,
    }


@router.post("/auth/staff/login", response_model=TokenOut)
def staff_login(body: LoginIn, db: Session = Depends(get_db)):
    """Staff sign-in for yard, brand, council, partner and admin portal users."""
    set_context(db, PUBLIC_PRINCIPAL)
    staff = db.execute(select(StaffUser).where(StaffUser.username == body.username.strip().lower())).scalars().first()
    if staff is None or not staff.active or not security.verify_secret(body.password, staff.password_hash):
        raise HTTPException(401, "Username or password is not correct.")
    extra: dict = {"org_id": staff.org_id}
    if staff.role == "yard":
        if not staff.yard_id:
            raise HTTPException(403, "This account is not linked to a scrap yard.")
        extra["yard_id"] = staff.yard_id
    elif staff.role == "partner":
        if not staff.partner_id:
            raise HTTPException(403, "This account is not linked to a partner store.")
        extra["partner_id"] = staff.partner_id
    token, expires = security.create_token(staff.id, staff.role, **extra)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires,
        "role": staff.role,
        "display_name": staff.display_name,
    }
