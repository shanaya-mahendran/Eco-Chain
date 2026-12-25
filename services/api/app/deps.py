"""FastAPI dependencies: database session, token principal, role checks."""
from __future__ import annotations

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import security
from .config import config
from .db import SessionLocal, set_context
from .models import Collector, Household, StaffUser
from .security import Principal

bearer = HTTPBearer(auto_error=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _unauthorized(detail: str = "Not signed in.") -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def _principal_from_payload(db: Session, payload: dict) -> Principal:
    role = payload.get("role")
    sub = str(payload.get("sub") or "")
    if role == "household":
        principal = Principal(role="household", user_id=sub)
    elif role == "collector":
        principal = Principal(role="collector", user_id=sub)
    elif role == "admin":
        principal = Principal(role="admin", user_id=sub, staff_id=sub)
    elif role == "yard":
        principal = Principal(role="yard", user_id=str(payload.get("yard_id") or ""), staff_id=sub,
                              org_id=payload.get("org_id"))
    elif role == "partner":
        principal = Principal(role="partner", user_id=str(payload.get("partner_id") or ""), staff_id=sub,
                              org_id=payload.get("org_id"))
    elif role in ("brand", "council"):
        principal = Principal(role=role, user_id=sub, staff_id=sub, org_id=payload.get("org_id"))
    else:
        raise _unauthorized("Unknown role.")
    set_context(db, principal)

    if role == "household":
        household = db.get(Household, sub)
        if household is None or household.status != "active":
            raise _unauthorized("Household is not active.")
    elif role == "collector":
        collector = db.get(Collector, sub)
        if collector is None or not collector.active:
            raise _unauthorized("Collector account is not active.")
    elif role in ("yard", "partner"):
        if not principal.user_id:
            raise _unauthorized("This account is not linked to a business.")
        staff = db.get(StaffUser, sub)
        if staff is None or not staff.active:
            raise _unauthorized("Staff account is not active.")
    else:
        staff = db.get(StaffUser, sub)
        if staff is None or not staff.active or staff.role != role:
            raise _unauthorized("Staff account is not active.")
    return principal


def _supabase_principal(db: Session, token: str) -> Principal:
    """Optional Supabase Auth adapter: accept a Supabase access token and map it to an account."""
    if not (config.supabase_jwt_secret and config.supabase_url):
        raise _unauthorized("Invalid token.")
    try:
        claims = jwt.decode(token, config.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated")
    except jwt.InvalidTokenError:
        raise _unauthorized("Invalid token.")
    supabase_sub = claims.get("sub")
    if not supabase_sub:
        raise _unauthorized("Invalid token.")
    set_context(db, Principal(role="public_flow", user_id=""))
    staff = (
        db.execute(select(StaffUser).where(StaffUser.supabase_user_id == supabase_sub, StaffUser.active.is_(True)))
        .scalars()
        .first()
    )
    if staff is not None:
        payload = {"role": staff.role, "sub": staff.id, "yard_id": staff.yard_id, "partner_id": staff.partner_id,
                   "org_id": staff.org_id}
        return _principal_from_payload(db, payload)
    collector = (
        db.execute(select(Collector).where(Collector.supabase_user_id == supabase_sub, Collector.active.is_(True)))
        .scalars()
        .first()
    )
    if collector is not None:
        return _principal_from_payload(db, {"role": "collector", "sub": collector.id})
    raise _unauthorized("No EcoChain account is linked to this sign-in.")


def get_principal(request: Request, db: Session = Depends(get_db),
                  creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Principal:
    if creds is None or not creds.credentials:
        raise _unauthorized()
    token = creds.credentials
    try:
        payload = security.decode_token(token)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Token expired. Sign in again.")
    except jwt.InvalidTokenError:
        return _supabase_principal(db, token)
    return _principal_from_payload(db, payload)


def require_roles(*roles: str):
    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if principal.role not in roles:
            raise HTTPException(status_code=403, detail="You do not have access to this data.")
        return principal

    return dependency

