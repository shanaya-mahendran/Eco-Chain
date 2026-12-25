"""Anonymised recovery reports and coverage reports, with CSV and PDF export.

Estimated weights (pickup bag presets) and weighed weights (scrap yard scales) describe the
same material at different stages, so they are reported separately and never added together.
Groups too small to stay anonymous are suppressed.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from .config import config
from .constants import COLOMBO
from .models import Household, ScrapYard, Sale, Transaction, TransactionItem, WasteType, utcnow
from .settings_service import get_settings

METHOD_NOTE = (
    "Estimated kg is calculated from bag counts and preset weights at pickup. "
    "Weighed kg comes from scrap yard scales at sale. The two describe the same material at "
    "different stages and are never added together. Groups below the anonymity threshold are hidden."
)


def _day_bounds(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    start = datetime(date_from.year, date_from.month, date_from.day, tzinfo=COLOMBO).astimezone(timezone.utc)
    end_local = datetime(date_to.year, date_to.month, date_to.day, tzinfo=COLOMBO) + timedelta(days=1)
    return start, end_local.astimezone(timezone.utc)


def _record_hash(body: dict) -> str:
    """HMAC over the report content. The timestamp is left out so the same data hashes the same."""
    content = {k: v for k, v in body.items() if k not in ("record_hash", "generated_at")}
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hmac.new(config.report_hash_secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def build_recovery_report(db, date_from: date, date_to: date, district: str | None = None,
                          material: str | None = None, now: datetime | None = None) -> dict:
    now = now or utcnow()
    s = get_settings(db)
    k = int(s["suppression_min_households"])
    start, end = _day_bounds(date_from, date_to)

    # --- Estimated: from credited pickups. Only explicit, non-location columns are read.
    est_query = (
        select(
            Transaction.id,
            Transaction.household_id,
            Transaction.collector_id,
            Transaction.captured_at,
            TransactionItem.estimated_kg,
            WasteType.code,
            WasteType.category,
            Household.district,
        )
        .join(TransactionItem, TransactionItem.transaction_id == Transaction.id)
        .join(WasteType, WasteType.id == TransactionItem.waste_type_id)
        .join(Household, Household.id == Transaction.household_id)
        .where(Transaction.status == "credited", Transaction.captured_at >= start, Transaction.captured_at < end)
    )
    if district:
        est_query = est_query.where(Household.district == district)
    if material:
        est_query = est_query.where(WasteType.code == material)
    est_rows = db.execute(est_query).all()

    groups: dict[tuple, dict] = {}
    for r in est_rows:
        month = r.captured_at.astimezone(COLOMBO).strftime("%Y-%m")
        key = (r.code, r.category, r.district, month)
        g = groups.setdefault(key, {"material": r.code, "category": r.category, "district": r.district,
                                    "month": month, "households": set(), "transactions": set(), "estimated_kg": 0.0})
        g["households"].add(r.household_id)
        g["transactions"].add(r.id)
        g["estimated_kg"] += float(r.estimated_kg)
    estimated_groups = []
    for g in sorted(groups.values(), key=lambda x: (x["district"], x["material"], x["month"])):
        suppressed = len(g["households"]) < k
        estimated_groups.append({
            "material": g["material"],
            "category": g["category"],
            "district": g["district"],
            "month": g["month"],
            "suppressed": suppressed,
            "households": None if suppressed else len(g["households"]),
            "transactions": None if suppressed else len(g["transactions"]),
            "estimated_kg": None if suppressed else round(g["estimated_kg"], 2),
        })
    est_total_kg = round(sum(g["estimated_kg"] for g in estimated_groups if not g["suppressed"]), 2)
    est_total_tx = sum(g["transactions"] for g in estimated_groups if not g["suppressed"])

    # --- Weighed: from confirmed yard sales. Never merged with estimated kg.
    weighed_query = (
        select(
            Sale.id,
            Sale.collector_id,
            Sale.weight_kg,
            Sale.value,
            Sale.confirmed_at,
            WasteType.code,
            WasteType.category,
            ScrapYard.district,
        )
        .join(WasteType, WasteType.id == Sale.waste_type_id)
        .join(ScrapYard, ScrapYard.id == Sale.yard_id)
        .where(Sale.status == "confirmed", Sale.confirmed_at >= start, Sale.confirmed_at < end)
    )
    if district:
        weighed_query = weighed_query.where(ScrapYard.district == district)
    if material:
        weighed_query = weighed_query.where(WasteType.code == material)
    weighed_rows = db.execute(weighed_query).all()
    wgroups: dict[tuple, dict] = {}
    for r in weighed_rows:
        month = r.confirmed_at.astimezone(COLOMBO).strftime("%Y-%m")
        key = (r.code, r.category, r.district, month)
        g = wgroups.setdefault(key, {"material": r.code, "category": r.category, "district": r.district,
                                     "month": month, "collectors": set(), "sales": 0, "weighed_kg": 0.0, "value": 0.0})
        g["collectors"].add(r.collector_id)
        g["sales"] += 1
        g["weighed_kg"] += float(r.weight_kg or 0.0)
        g["value"] += float(r.value or 0.0)
    weighed_groups = []
    for g in sorted(wgroups.values(), key=lambda x: (x["district"], x["material"], x["month"])):
        suppressed = len(g["collectors"]) < k
        weighed_groups.append({
            "material": g["material"],
            "category": g["category"],
            "district": g["district"],
            "month": g["month"],
            "suppressed": suppressed,
            "collectors": None if suppressed else len(g["collectors"]),
            "sales": None if suppressed else g["sales"],
            "weighed_kg": None if suppressed else round(g["weighed_kg"], 2),
            "value_lkr": None if suppressed else round(g["value"], 2),
        })
    w_total_kg = round(sum(g["weighed_kg"] for g in weighed_groups if not g["suppressed"]), 2)
    w_total_value = round(sum(g["value_lkr"] for g in weighed_groups if not g["suppressed"]), 2)

    body = {
        "report": "recovery",
        "generated_at": now.isoformat(),
        "period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
        "filters": {"district": district, "material": material},
        "method_note": METHOD_NOTE,
        "suppression_min": k,
        "estimated": {
            "source": "pickup bag presets",
            "groups": estimated_groups,
            "totals": {"estimated_kg": est_total_kg, "transactions": est_total_tx},
            "suppressed_groups": sum(1 for g in estimated_groups if g["suppressed"]),
        },
        "weighed": {
            "source": "scrap yard scales",
            "groups": weighed_groups,
            "totals": {"weighed_kg": w_total_kg, "value_lkr": w_total_value},
            "suppressed_groups": sum(1 for g in weighed_groups if g["suppressed"]),
        },
    }
    body["record_hash"] = _record_hash(body)
    return body


def build_coverage_report(db, date_from: date, date_to: date, now: datetime | None = None) -> dict:
    now = now or utcnow()
    s = get_settings(db)
    k = int(s["suppression_min_households"])
    start, end = _day_bounds(date_from, date_to)
    households = db.execute(select(Household.id, Household.district, Household.ward)).all()
    from .models import PickupRequest

    requests = db.execute(
        select(PickupRequest.id, PickupRequest.household_id, PickupRequest.status, PickupRequest.local_date,
               PickupRequest.requested_at).where(PickupRequest.requested_at >= start, PickupRequest.requested_at < end)
    ).all()
    credited = db.execute(
        select(Transaction.id, Transaction.household_id, Transaction.captured_at).where(
            Transaction.status == "credited", Transaction.captured_at >= start, Transaction.captured_at < end)
    ).all()
    household_geo = {h.id: (h.district, h.ward) for h in households}
    wards: dict[tuple, dict] = {}
    for h in households:
        key = (h.district, h.ward)
        w = wards.setdefault(key, {"district": h.district, "ward": h.ward, "households": set(),
                                   "requests": 0, "credited": 0, "unmatched": 0, "held": 0, "last_pickup": None})
        w["households"].add(h.id)
    for r in requests:
        geo = household_geo.get(r.household_id)
        if not geo:
            continue
        w = wards.setdefault((geo[0], geo[1]), {"district": geo[0], "ward": geo[1], "households": set(),
                                                "requests": 0, "credited": 0, "unmatched": 0, "held": 0,
                                                "last_pickup": None})
        w["requests"] += 1
        if r.status == "expired":
            w["unmatched"] += 1
        if r.status == "held":
            w["held"] += 1
    for t in credited:
        geo = household_geo.get(t.household_id)
        if not geo:
            continue
        w = wards.get((geo[0], geo[1]))
        if w is None:
            continue
        w["credited"] += 1
        day = t.captured_at.astimezone(COLOMBO).date().isoformat()
        if w["last_pickup"] is None or day > w["last_pickup"]:
            w["last_pickup"] = day
    out_wards = []
    for w in sorted(wards.values(), key=lambda x: (x["district"], x["ward"])):
        suppressed = len(w["households"]) < k
        out_wards.append({
            "district": w["district"],
            "ward": w["ward"],
            "suppressed": suppressed,
            "households": None if suppressed else len(w["households"]),
            "requests": None if suppressed else w["requests"],
            "credited_pickups": None if suppressed else w["credited"],
            "unmatched_requests": None if suppressed else w["unmatched"],
            "held_pickups": None if suppressed else w["held"],
            "last_pickup": None if suppressed else w["last_pickup"],
        })
    by_district: dict[str, dict] = {}
    for w in out_wards:
        if w["suppressed"]:
            continue
        d = by_district.setdefault(w["district"], {"district": w["district"], "wards": 0, "households": 0,
                                                   "requests": 0, "credited_pickups": 0, "unmatched_requests": 0})
        d["wards"] += 1
        d["households"] += w["households"]
        d["requests"] += w["requests"]
        d["credited_pickups"] += w["credited_pickups"]
        d["unmatched_requests"] += w["unmatched_requests"]
    body = {
        "report": "coverage",
        "generated_at": now.isoformat(),
        "period": {"from": date_from.isoformat(), "to": date_to.isoformat()},
        "method_note": METHOD_NOTE,
        "suppression_min": k,
        "districts": sorted(by_district.values(), key=lambda x: x["district"]),
        "wards": out_wards,
        "suppressed_wards": sum(1 for w in out_wards if w["suppressed"]),
    }
    body["record_hash"] = _record_hash(body)
    return body


# --- exports ------------------------------------------------------------------

def recovery_csv(report: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["EcoChain recovery report"])
    w.writerow(["Period", report["period"]["from"], "to", report["period"]["to"]])
    w.writerow(["District filter", report["filters"].get("district") or "all"])
    w.writerow(["Material filter", report["filters"].get("material") or "all"])
    w.writerow(["Method note", report["method_note"]])
    w.writerow([])
    w.writerow(["ESTIMATED (pickup bag presets)"])
    w.writerow(["material", "category", "district", "month", "households", "transactions", "estimated_kg"])
    for g in report["estimated"]["groups"]:
        w.writerow([g["material"], g["category"], g["district"], g["month"],
                    "hidden" if g["suppressed"] else g["households"],
                    "hidden" if g["suppressed"] else g["transactions"],
                    "hidden" if g["suppressed"] else g["estimated_kg"]])
    w.writerow(["TOTAL estimated_kg (visible groups only)", report["estimated"]["totals"]["estimated_kg"]])
    w.writerow([])
    w.writerow(["WEIGHED (scrap yard scales) - not comparable with estimated kg"])
    w.writerow(["material", "category", "district", "month", "collectors", "sales", "weighed_kg", "value_lkr"])
    for g in report["weighed"]["groups"]:
        w.writerow([g["material"], g["category"], g["district"], g["month"],
                    "hidden" if g["suppressed"] else g["collectors"],
                    "hidden" if g["suppressed"] else g["sales"],
                    "hidden" if g["suppressed"] else g["weighed_kg"],
                    "hidden" if g["suppressed"] else g["value_lkr"]])
    w.writerow(["TOTAL weighed_kg (visible groups only)", report["weighed"]["totals"]["weighed_kg"]])
    w.writerow([])
    w.writerow(["Record hash (HMAC-SHA256)", report["record_hash"]])
    return buf.getvalue().encode("utf-8")


def _pdf_bytes(title: str, lines: list[str]) -> bytes:
    from fpdf import FPDF

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=9)
    for line in lines:
        if not line.strip():
            pdf.ln(3)
            continue
        safe = line.replace("\u2014", "-").encode("latin-1", "replace").decode("latin-1")
        pdf.multi_cell(0, 5, safe, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Courier", size=7)
    data = pdf.output()
    return bytes(data)


def recovery_pdf(report: dict) -> bytes:
    lines = [
        f"Period: {report['period']['from']} to {report['period']['to']}",
        f"Filters: district={report['filters'].get('district') or 'all'}, material={report['filters'].get('material') or 'all'}",
        f"Method note: {report['method_note']}",
        f"Suppression: groups under {report['suppression_min']} households/collectors are hidden.",
        "",
        "ESTIMATED RECOVERY (pickup bag presets)",
    ]
    for g in report["estimated"]["groups"]:
        if g["suppressed"]:
            lines.append(f"  {g['district']} | {g['material']} | {g['month']} | hidden (small group)")
        else:
            lines.append(f"  {g['district']} | {g['material']} | {g['month']} | {g['households']} households | {g['transactions']} pickups | {g['estimated_kg']} kg")
    lines.append(f"  Total estimated kg (visible groups): {report['estimated']['totals']['estimated_kg']}")
    lines.append("")
    lines.append("WEIGHED RECOVERY (scrap yard scales) - not comparable with estimated kg")
    for g in report["weighed"]["groups"]:
        if g["suppressed"]:
            lines.append(f"  {g['district']} | {g['material']} | {g['month']} | hidden (small group)")
        else:
            lines.append(f"  {g['district']} | {g['material']} | {g['month']} | {g['collectors']} collectors | {g['sales']} sales | {g['weighed_kg']} kg | Rs. {g['value_lkr']}")
    lines.append(f"  Total weighed kg (visible groups): {report['weighed']['totals']['weighed_kg']}")
    lines.append("")
    lines.append(f"Record hash (HMAC-SHA256): {report['record_hash']}")
    return _pdf_bytes("EcoChain recovery report", lines)


def coverage_csv(report: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["EcoChain coverage report"])
    w.writerow(["Period", report["period"]["from"], "to", report["period"]["to"]])
    w.writerow(["Method note", report["method_note"]])
    w.writerow([])
    w.writerow(["district", "ward", "households", "requests", "credited_pickups", "unmatched_requests", "held_pickups", "last_pickup"])
    for row in report["wards"]:
        if row["suppressed"]:
            w.writerow([row["district"], row["ward"], "hidden", "hidden", "hidden", "hidden", "hidden", "hidden"])
        else:
            w.writerow([row["district"], row["ward"], row["households"], row["requests"], row["credited_pickups"],
                        row["unmatched_requests"], row["held_pickups"], row["last_pickup"]])
    w.writerow([])
    w.writerow(["Record hash (HMAC-SHA256)", report["record_hash"]])
    return buf.getvalue().encode("utf-8")


def coverage_pdf(report: dict) -> bytes:
    lines = [
        f"Period: {report['period']['from']} to {report['period']['to']}",
        f"Method note: {report['method_note']}",
        f"Suppression: wards under {report['suppression_min']} households are hidden.",
        "",
        "DISTRICT SUMMARY",
    ]
    for d in report["districts"]:
        lines.append(f"  {d['district']} | {d['wards']} wards | {d['households']} households | {d['requests']} requests | {d['credited_pickups']} credited | {d['unmatched_requests']} unmatched")
    lines.append("")
    lines.append("WARDS")
    for row in report["wards"]:
        if row["suppressed"]:
            lines.append(f"  {row['district']} | {row['ward']} | hidden (small group)")
        else:
            lines.append(f"  {row['district']} | {row['ward']} | {row['households']} households | {row['requests']} requests | {row['credited_pickups']} credited | {row['unmatched_requests']} unmatched | last {row['last_pickup']}")
    lines.append("")
    lines.append(f"Record hash (HMAC-SHA256): {report['record_hash']}")
    return _pdf_bytes("EcoChain coverage report", lines)
