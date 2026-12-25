"""Recovery (brand) and coverage (council) dashboards with CSV and PDF export."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from .. import reports
from ..audit import audit
from ..constants import COLOMBO
from ..db import set_context
from ..deps import get_db, require_roles
from ..models import utcnow
from ..security import SYSTEM_PRINCIPAL, Principal

router = APIRouter()


def _range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = utcnow().astimezone(COLOMBO).date()
    d_to = date_to or today
    d_from = date_from or (d_to - timedelta(days=89))
    if d_from > d_to:
        raise HTTPException(422, "date_from must be on or before date_to.")
    if (d_to - d_from).days > 366:
        raise HTTPException(422, "Choose a period of one year or less.")
    return d_from, d_to


def _run_recovery(db: Session, date_from: date | None, date_to: date | None, district: str | None,
                  material: str | None) -> dict:
    d_from, d_to = _range(date_from, date_to)
    # Brand and council accounts have no direct row access under RLS. After the role check,
    # the report reads aggregate columns only (no locations, no identifiers beyond grouped counts).
    set_context(db, SYSTEM_PRINCIPAL)
    return reports.build_recovery_report(db, d_from, d_to, district, material)


@router.get("/reports/recovery")
def recovery_report(date_from: date | None = Query(default=None), date_to: date | None = Query(default=None),
                    district: str | None = Query(default=None), material: str | None = Query(default=None),
                    db: Session = Depends(get_db),
                    principal: Principal = Depends(require_roles("brand", "council", "admin"))) -> dict[str, Any]:
    report = _run_recovery(db, date_from, date_to, district, material)
    audit(db, principal.role, principal.staff_id, "report.recovery.viewed", "report", None,
          {"from": report["period"]["from"], "to": report["period"]["to"], "district": district,
           "material": material, "record_hash": report["record_hash"]})
    db.commit()
    return report


@router.get("/reports/recovery/export")
def recovery_export(date_from: date | None = Query(default=None), date_to: date | None = Query(default=None),
                    district: str | None = Query(default=None), material: str | None = Query(default=None),
                    format: Literal["csv", "pdf"] = Query(default="csv"),
                    db: Session = Depends(get_db),
                    principal: Principal = Depends(require_roles("brand", "council", "admin"))):
    report = _run_recovery(db, date_from, date_to, district, material)
    data = reports.recovery_csv(report) if format == "csv" else reports.recovery_pdf(report)
    audit(db, principal.role, principal.staff_id, "report.recovery.exported", "report", None,
          {"format": format, "from": report["period"]["from"], "to": report["period"]["to"],
           "record_hash": report["record_hash"]})
    db.commit()
    media = "text/csv; charset=utf-8" if format == "csv" else "application/pdf"
    filename = f"ecochain-recovery-{report['period']['from']}-{report['period']['to']}.{format}"
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _run_coverage(db: Session, date_from: date | None, date_to: date | None) -> dict:
    d_from, d_to = _range(date_from, date_to)
    set_context(db, SYSTEM_PRINCIPAL)
    return reports.build_coverage_report(db, d_from, d_to)


@router.get("/reports/coverage")
def coverage_report(date_from: date | None = Query(default=None), date_to: date | None = Query(default=None),
                    db: Session = Depends(get_db),
                    principal: Principal = Depends(require_roles("council", "admin"))) -> dict[str, Any]:
    report = _run_coverage(db, date_from, date_to)
    audit(db, principal.role, principal.staff_id, "report.coverage.viewed", "report", None,
          {"from": report["period"]["from"], "to": report["period"]["to"], "record_hash": report["record_hash"]})
    db.commit()
    return report


@router.get("/reports/coverage/export")
def coverage_export(date_from: date | None = Query(default=None), date_to: date | None = Query(default=None),
                    format: Literal["csv", "pdf"] = Query(default="csv"),
                    db: Session = Depends(get_db),
                    principal: Principal = Depends(require_roles("council", "admin"))):
    report = _run_coverage(db, date_from, date_to)
    data = reports.coverage_csv(report) if format == "csv" else reports.coverage_pdf(report)
    audit(db, principal.role, principal.staff_id, "report.coverage.exported", "report", None,
          {"format": format, "from": report["period"]["from"], "to": report["period"]["to"],
           "record_hash": report["record_hash"]})
    db.commit()
    media = "text/csv; charset=utf-8" if format == "csv" else "application/pdf"
    filename = f"ecochain-coverage-{report['period']['from']}-{report['period']['to']}.{format}"
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})
