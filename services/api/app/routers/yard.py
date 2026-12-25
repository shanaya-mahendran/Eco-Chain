"""Scrap yard endpoints: publish daily prices, confirm sales, disputes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import points, sales, serializers
from ..audit import audit
from ..constants import COLOMBO
from ..deps import get_db, require_roles
from ..models import Collector, DailyPrice, Sale, ScrapYard, StaffUser, WasteType, utcnow
from ..schemas import DisputeIn, PricePublishIn, WeightIn
from ..security import Principal

router = APIRouter()


def _yard(db: Session, principal: Principal) -> ScrapYard:
    yard = db.get(ScrapYard, principal.user_id)
    if yard is None:
        raise HTTPException(404, "Scrap yard not found.")
    return yard


def _staff(db: Session, principal: Principal) -> StaffUser:
    staff = db.get(StaffUser, principal.staff_id or "")
    if staff is None:
        raise HTTPException(401, "Staff account not found.")
    return staff


def _market_http(exc: sales.MarketError) -> HTTPException:
    if exc.detail:
        return HTTPException(status_code=exc.status, detail={"code": exc.code, "message": exc.message, **exc.detail})
    return HTTPException(status_code=exc.status, detail=exc.message)


@router.get("/yard/me")
def yard_me(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("yard"))) -> dict[str, Any]:
    yard = _yard(db, principal)
    return {"id": yard.id, "name": yard.name, "district": yard.district, "lat": yard.lat, "lng": yard.lng,
            "accepted_materials": yard.accepted_materials, "commission_rate": yard.commission_rate}


@router.get("/yard/prices")
def yard_prices(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("yard"))) -> dict[str, Any]:
    yard = _yard(db, principal)
    today = utcnow().astimezone(COLOMBO).date()
    rows = []
    for code in yard.accepted_materials or []:
        try:
            wt = points.get_rate(db, code, today)
        except ValueError:
            continue
        price = (
            db.execute(
                select(DailyPrice)
                .where(DailyPrice.yard_id == yard.id, DailyPrice.waste_type_id == wt.id,
                       DailyPrice.effective_date <= today)
                .order_by(DailyPrice.effective_date.desc())
            )
            .scalars()
            .first()
        )
        rows.append({
            "waste_type_code": wt.code,
            "material_name": wt.name_en,
            "price_per_kg": float(price.price_per_kg) if price is not None else None,
            "effective_date": price.effective_date.isoformat() if price is not None else None,
            "is_today": bool(price is not None and price.effective_date == today),
        })
    return {"yard_id": yard.id, "today": today.isoformat(), "prices": rows}


@router.post("/yard/prices/publish")
def publish_prices(body: PricePublishIn, db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("yard"))) -> dict[str, Any]:
    yard = _yard(db, principal)
    staff = _staff(db, principal)
    try:
        result = sales.publish_prices(db, yard, staff, body.prices, body.confirm)
    except sales.MarketError as exc:
        db.rollback()
        raise _market_http(exc)
    db.commit()
    return result


@router.get("/yard/sales")
def yard_sales(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("yard"))) -> dict[str, Any]:
    yard = _yard(db, principal)
    rows = (
        db.execute(select(Sale).where(Sale.yard_id == yard.id).order_by(Sale.created_at.desc()).limit(100))
        .scalars()
        .all()
    )
    return {"sales": [serializers.sale_dict(db, s) for s in rows]}


@router.post("/yard/sales/{sale_id}/confirm")
def confirm_sale(sale_id: str, body: WeightIn, db: Session = Depends(get_db),
                 principal: Principal = Depends(require_roles("yard"))) -> dict[str, Any]:
    yard = _yard(db, principal)
    staff = _staff(db, principal)
    sale = db.get(Sale, sale_id)
    if sale is None or sale.yard_id != yard.id:
        raise HTTPException(404, "Sale not found.")
    try:
        sales.confirm_sale(db, sale, body.weight_kg, staff)
    except sales.MarketError as exc:
        db.rollback()
        raise _market_http(exc)
    db.commit()
    return serializers.sale_dict(db, sale)


@router.post("/yard/sales/{sale_id}/dispute")
def dispute_sale(sale_id: str, body: DisputeIn, db: Session = Depends(get_db),
                 principal: Principal = Depends(require_roles("yard"))) -> dict[str, Any]:
    yard = _yard(db, principal)
    staff = _staff(db, principal)
    sale = db.get(Sale, sale_id)
    if sale is None or sale.yard_id != yard.id:
        raise HTTPException(404, "Sale not found.")
    try:
        sales.dispute_sale(db, sale, body.reason, "yard", staff.id)
    except sales.MarketError as exc:
        db.rollback()
        raise _market_http(exc)
    db.commit()
    return serializers.sale_dict(db, sale)
