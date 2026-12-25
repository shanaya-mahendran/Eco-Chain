"""Redemption: hold points, create a single-use expiring voucher, debit on use, release on expiry."""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from . import points as points_mod
from .audit import audit
from .constants import COLOMBO
from .models import Partner, Settlement, Voucher, utcnow
from .security import gen_numeric
from .settings_service import get_settings


class VoucherError(Exception):
    def __init__(self, code: str, status: int = 400, message: str | None = None):
        super().__init__(code)
        self.code = code
        self.status = status
        self.message = message or code


def _unique_code(db) -> str:
    for _ in range(20):
        code = gen_numeric(8)
        if db.execute(select(Voucher.id).where(Voucher.code == code)).first() is None:
            return code
    raise VoucherError("code_generation_failed", 500, "Could not create a voucher code. Try again.")


def create_voucher(db, household_id: str, partner_id: str, points_cost: int, actor: str = "household",
                   now: datetime | None = None) -> Voucher:
    now = now or utcnow()
    s = get_settings(db)
    presets = [int(p) for p in (s.get("voucher_presets") or [])]
    if points_cost <= 0 or (presets and points_cost not in presets):
        raise VoucherError("invalid_points_cost", 422, f"Choose a voucher value: {', '.join(map(str, presets))} points.")
    partner = db.get(Partner, partner_id)
    if partner is None or not partner.active:
        raise VoucherError("partner_not_found", 404, "This store is not available.")
    balance = points_mod.balance(db, household_id)
    if balance < points_cost:
        raise VoucherError("insufficient_points", 409, f"You need {points_cost - balance} more points for this voucher.")
    expires = now + timedelta(days=int(s["voucher_expiry_days"]))
    voucher = Voucher(
        household_id=household_id,
        partner_id=partner_id,
        points_cost=points_cost,
        code=_unique_code(db),
        status="active",
        expires_at=expires,
    )
    db.add(voucher)
    db.flush()
    hold = points_mod.add_entry(db, household_id, "hold", -points_cost, voucher_id=voucher.id,
                                note=f"Voucher hold at {partner.name}", created_by=actor)
    voucher.hold_ledger_id = hold.id
    db.flush()
    audit(db, actor, household_id, "voucher.created", "voucher", voucher.id,
          {"partner_id": partner_id, "points_cost": points_cost, "expires_at": expires.isoformat()})
    return voucher


def voucher_value(db, voucher: Voucher) -> float:
    s = get_settings(db)
    return round(voucher.points_cost * float(s["points_value_lkr"]), 2)


def _open_settlement(db, partner_id: str, now: datetime) -> Settlement:
    local_today = now.astimezone(COLOMBO).date()
    first = local_today.replace(day=1)
    last = local_today.replace(day=calendar.monthrange(local_today.year, local_today.month)[1])
    row = (
        db.execute(
            select(Settlement).where(
                Settlement.partner_id == partner_id,
                Settlement.status == "pending",
                Settlement.period_start == first,
                Settlement.period_end == last,
            )
        )
        .scalars()
        .first()
    )
    if row is None:
        row = Settlement(partner_id=partner_id, period_start=first, period_end=last, total_amount=0.0, status="pending")
        db.add(row)
        db.flush()
    return row


def expire_voucher(db, voucher: Voucher, now: datetime, note: str = "Voucher expired: hold released") -> None:
    if voucher.status != "active":
        return
    voucher.status = "expired"
    points_mod.add_entry(db, voucher.household_id, "release", voucher.points_cost, voucher_id=voucher.id,
                         note=note, created_by="system")
    db.flush()
    audit(db, "system", None, "voucher.expired", "voucher", voucher.id, {"points_released": voucher.points_cost})


def redeem_voucher(db, code: str, staff, now: datetime | None = None) -> dict:
    now = now or utcnow()
    normalized = (code or "").strip().upper()
    # Look up under the system context so a voucher owned by another store is still found
    # (RLS would otherwise hide it and turn a 403 into a 404).
    from .db import set_context
    from .security import SYSTEM_PRINCIPAL
    prev_principal = db.info.get("principal")
    set_context(db, SYSTEM_PRINCIPAL)
    try:
        voucher = db.execute(select(Voucher).where(Voucher.code == normalized)).scalars().first()
    finally:
        if prev_principal is not None:
            set_context(db, prev_principal)
    if voucher is None:
        raise VoucherError("voucher_not_found", 404, "Check the code and try again.")
    if voucher.partner_id != staff.partner_id:
        raise VoucherError("wrong_partner", 403, "This voucher is for another store.")
    if voucher.status == "redeemed":
        raise VoucherError("voucher_used", 409, "This voucher was already used.")
    if voucher.status == "cancelled":
        raise VoucherError("voucher_cancelled", 410, "This voucher was cancelled.")
    if voucher.status == "expired":
        raise VoucherError("voucher_expired", 410, "This voucher has expired.")
    if voucher.expires_at <= now:
        expire_voucher(db, voucher, now)
        raise VoucherError("voucher_expired", 410, "This voucher has expired.")
    value = voucher_value(db, voucher)
    partner = db.get(Partner, voucher.partner_id)
    voucher.status = "redeemed"
    voucher.redeemed_at = now
    voucher.redeemed_by = staff.id
    # Debit the points on use and release the matching hold: net balance unchanged at redemption.
    points_mod.add_entry(db, voucher.household_id, "debit", -voucher.points_cost, voucher_id=voucher.id,
                         note=f"Voucher redeemed at {partner.name if partner else 'partner store'}",
                         created_by=f"staff:{staff.username}")
    points_mod.add_entry(db, voucher.household_id, "release", voucher.points_cost, voucher_id=voucher.id,
                         note="Release voucher hold on redemption", created_by="system")
    settlement = _open_settlement(db, voucher.partner_id, now)
    settlement.total_amount = round(float(settlement.total_amount or 0.0) + value, 2)
    voucher.settlement_id = settlement.id
    db.flush()
    audit(db, "partner", staff.id, "voucher.redeemed", "voucher", voucher.id,
          {"partner_id": voucher.partner_id, "value_lkr": value, "settlement_id": settlement.id})
    return {"voucher_id": voucher.id, "status": "redeemed", "value_lkr": value,
            "points_cost": voucher.points_cost, "settlement_id": settlement.id}


def expire_vouchers(db, now: datetime | None = None) -> int:
    """Worker task: expire vouchers and release their held points."""
    now = now or utcnow()
    rows = (
        db.execute(select(Voucher).where(Voucher.status == "active", Voucher.expires_at <= now))
        .scalars()
        .all()
    )
    for v in rows:
        expire_voucher(db, v, now)
    db.flush()
    return len(rows)
