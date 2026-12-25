"""Collector endpoints: profile, offers, verification sync, prices, route, sales, earnings."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import matching, points, routing, sales, serializers, verification
from ..audit import audit
from ..constants import COLOMBO
from ..deps import get_db, require_roles
from ..models import Collector, PickupRequest, Sale, Transaction, utcnow
from ..schemas import (
    CollectorSelfUpdateIn,
    DisputeIn,
    SaleCreateIn,
    VerifySyncIn,
    VerifySyncOut,
)
from ..security import Principal
from ..settings_service import get_settings

router = APIRouter()


def _collector(db: Session, principal: Principal) -> Collector:
    collector = db.get(Collector, principal.user_id)
    if collector is None:
        raise HTTPException(404, "Collector not found.")
    return collector


def _collector_me(db: Session, c: Collector) -> dict[str, Any]:
    txs = db.execute(select(Transaction).where(Transaction.collector_id == c.id)).scalars().all()
    credited = [t for t in txs if t.status == "credited"]
    held = [t for t in txs if t.status == "held"]
    return {
        "id": c.id,
        "username": c.username,
        "display_name": c.display_name,
        "vehicle_type": c.vehicle_type,
        "capacity_kg": c.capacity_kg,
        "district": c.district,
        "active": c.active,
        "available": c.available,
        "lat": c.lat,
        "lng": c.lng,
        "tally": {
            "credited_pickups": len(credited),
            "held_pickups": len(held),
            "points_credited": sum(t.points_awarded for t in credited),
        },
    }


@router.get("/collector/me")
def collector_me(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    return _collector_me(db, _collector(db, principal))


@router.patch("/collector/me")
def update_collector_me(body: CollectorSelfUpdateIn, db: Session = Depends(get_db),
                        principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    collector = _collector(db, principal)
    if body.available is not None:
        collector.available = body.available
    if body.lat is not None and body.lng is not None:
        collector.lat = body.lat
        collector.lng = body.lng
    collector.updated_at = utcnow()
    db.flush()
    if body.available is not None:
        audit(db, "collector", collector.id, "availability.changed", "collector", collector.id,
              {"available": collector.available})
    db.commit()
    return _collector_me(db, collector)


@router.get("/collector/offers")
def list_offers(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    collector = _collector(db, principal)
    now = utcnow()
    today = now.astimezone(COLOMBO).date()
    rows = (
        db.execute(
            select(PickupRequest)
            .where(
                PickupRequest.status == "offered",
                PickupRequest.offered_collector_id == collector.id,
                PickupRequest.offer_expires_at > now,
            )
            .order_by(PickupRequest.offered_at)
        )
        .scalars()
        .all()
    )
    offers = []
    for req in rows:
        try:
            _, est_points, est_kg = points.compute_items(db, req.items, today)
        except ValueError:
            est_points, est_kg = 0, 0.0
        offers.append({
            "request_id": req.id,
            "status": req.status,
            "area": {"district": req.area_district, "ward": req.area_ward},
            "items": req.items,
            "estimated_kg": est_kg,
            "estimated_points": est_points,
            "offered_at": serializers.iso(req.offered_at),
            "offer_expires_at": serializers.iso(req.offer_expires_at),
        })
    return {"offers": offers}


@router.post("/collector/offers/{request_id}/accept")
def accept_offer(request_id: str, db: Session = Depends(get_db),
                 principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    collector = _collector(db, principal)
    try:
        req = matching.accept_offer(db, request_id, collector.id)
    except matching.MatchingError as exc:
        db.commit()  # persist a timeout re-offer if one happened
        raise HTTPException(exc.status, exc.code)
    db.commit()
    db.refresh(req)
    return {"status": "accepted", "request": serializers.request_dict(db, req, for_collector=True)}


@router.post("/collector/offers/{request_id}/decline")
def decline_offer(request_id: str, db: Session = Depends(get_db),
                  principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    collector = _collector(db, principal)
    try:
        matching.decline_offer(db, request_id, collector.id)
    except matching.MatchingError as exc:
        db.rollback()
        raise HTTPException(exc.status, exc.code)
    db.commit()
    return {"status": "declined"}


@router.get("/collector/requests")
def collector_requests(db: Session = Depends(get_db),
                       principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    """Accepted pickups for this collector. The exact location is visible only after acceptance."""
    collector = _collector(db, principal)
    rows = (
        db.execute(
            select(PickupRequest)
            .where(
                PickupRequest.assigned_collector_id == collector.id,
                PickupRequest.status.in_(("accepted", "code_issued")),
            )
            .order_by(PickupRequest.accepted_at)
        )
        .scalars()
        .all()
    )
    return {"requests": [serializers.request_dict(db, r, for_collector=True) for r in rows]}


@router.post("/collector/verifications/sync", response_model=VerifySyncOut)
def sync_verifications(body: VerifySyncIn, db: Session = Depends(get_db),
                       principal: Principal = Depends(require_roles("collector"))):
    """Accept one or more offline verification events. Safe to call again with the same event IDs."""
    collector = _collector(db, principal)
    results = verification.sync_events(db, collector, body.events)
    db.commit()
    return {"results": results}


@router.get("/collector/verifications")
def list_verifications(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("collector")),
                       limit: int = Query(default=30, ge=1, le=100)) -> dict[str, Any]:
    collector = _collector(db, principal)
    rows = (
        db.execute(
            select(Transaction)
            .where(Transaction.collector_id == collector.id)
            .order_by(Transaction.captured_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return {
        "verifications": [
            {
                "id": t.id,
                "client_event_id": t.client_event_id,
                "status": t.status,
                "method": t.method,
                "captured_at": serializers.iso(t.captured_at),
                "received_at": serializers.iso(t.received_at),
                "points_awarded": t.points_awarded,
                "reason": t.reason,
                "reasons": [f["rule"] for f in (t.fraud_reasons or [])],
                "request_id": t.request_id,
                "distance_m": t.distance_m,
            }
            for t in rows
        ]
    }


@router.get("/collector/prices")
def collector_prices(db: Session = Depends(get_db), principal: Principal = Depends(require_roles("collector")),
                     lat: float | None = Query(default=None), lng: float | None = Query(default=None),
                     material: str | None = Query(default=None),
                     radius_m: float = Query(default=15000.0, ge=500, le=100000)) -> dict[str, Any]:
    collector = _collector(db, principal)
    use_lat = lat if lat is not None else collector.lat
    use_lng = lng if lng is not None else collector.lng
    if use_lat is None or use_lng is None:
        raise HTTPException(422, "Send lat and lng or set your location first.")
    now = utcnow()
    rows = sales.best_prices(db, use_lat, use_lng, radius_m, material, now)
    return {"as_of": now.isoformat(), "radius_m": radius_m, "rows": rows}


@router.get("/collector/route")
def collector_route(db: Session = Depends(get_db),
                    principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    collector = _collector(db, principal)
    return routing.build_route(db, collector)


@router.post("/collector/sales")
def create_sale(body: SaleCreateIn, db: Session = Depends(get_db),
                principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    collector = _collector(db, principal)
    try:
        sale = sales.create_sale(db, collector, body.yard_id, body.waste_type_code, body.estimated_kg, body.note)
    except sales.MarketError as exc:
        db.rollback()
        raise HTTPException(exc.status, exc.message)
    db.commit()
    return serializers.sale_dict(db, sale)


@router.get("/collector/sales")
def list_collector_sales(db: Session = Depends(get_db),
                         principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    collector = _collector(db, principal)
    rows = (
        db.execute(select(Sale).where(Sale.collector_id == collector.id).order_by(Sale.created_at.desc()).limit(50))
        .scalars()
        .all()
    )
    return {"sales": [serializers.sale_dict(db, s) for s in rows]}


@router.post("/collector/sales/{sale_id}/dispute")
def dispute_sale(sale_id: str, body: DisputeIn, db: Session = Depends(get_db),
                 principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    collector = _collector(db, principal)
    sale = db.get(Sale, sale_id)
    if sale is None or sale.collector_id != collector.id:
        raise HTTPException(404, "Sale not found.")
    try:
        sales.dispute_sale(db, sale, body.reason, "collector", collector.id)
    except sales.MarketError as exc:
        db.rollback()
        raise HTTPException(exc.status, exc.message)
    db.commit()
    return serializers.sale_dict(db, sale)


@router.get("/collector/earnings")
def collector_earnings(db: Session = Depends(get_db),
                       principal: Principal = Depends(require_roles("collector"))) -> dict[str, Any]:
    collector = _collector(db, principal)
    rows = (
        db.execute(select(Sale).where(Sale.collector_id == collector.id).order_by(Sale.created_at.desc()).limit(100))
        .scalars()
        .all()
    )
    sales_out = [serializers.sale_dict(db, s) for s in rows]
    confirmed = [s for s in sales_out if s["status"] == "confirmed"]
    pending = [s for s in sales_out if s["status"] == "pending"]
    disputed = [s for s in sales_out if s["status"] == "disputed"]
    txs = db.execute(select(Transaction).where(Transaction.collector_id == collector.id, Transaction.status == "credited")).scalars().all()
    monthly: dict[str, float] = {}
    for s in confirmed:
        if s["confirmed_at"]:
            dt = datetime.fromisoformat(s["confirmed_at"]).astimezone(COLOMBO)
            key = dt.strftime("%Y-%m")
            monthly[key] = round(monthly.get(key, 0.0) + float(s["value_lkr"] or 0.0), 2)
    return {
        "confirmed_value_lkr": round(sum(float(s["value_lkr"] or 0) for s in confirmed), 2),
        "confirmed_commission_lkr": round(sum(float(s["commission_lkr"] or 0) for s in confirmed), 2),
        "net_earnings_lkr": round(sum(float(s["net_lkr"] or 0) for s in confirmed), 2),
        "pending_sales": len(pending),
        "disputed_sales": len(disputed),
        "credited_pickups": len(txs),
        "it_pickups_points": sum(t.points_awarded for t in txs),
        "monthly_value_lkr": [{"month": k, "value_lkr": v} for k, v in sorted(monthly.items())],
        "sales": sales_out,
    }
