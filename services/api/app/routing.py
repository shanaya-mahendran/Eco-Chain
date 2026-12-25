"""Route planning: cluster a collector's open pickups into at most three zones and order stops.

Stop order uses the OSRM trip service when OSRM_URL is reachable. Otherwise it falls back
to nearest-neighbour ordering by straight-line distance.
"""
from __future__ import annotations

import json
import logging
import urllib.request

from sqlalchemy import select

from .config import config
from .geo import haversine_m, order_by_nearest
from .models import PickupRequest
from .settings_service import get_settings

log = logging.getLogger("eco.routing")


def kmeans_assign(coords: list[tuple[float, float]], k: int, iterations: int = 12) -> list[int]:
    """Deterministic k-means on lat/lng. Returns a zone index per point."""
    n = len(coords)
    if n == 0 or k <= 0:
        return []
    k = min(k, n)
    if k == 1:
        return [0] * n
    # Deterministic init: first point, then farthest points from the chosen set.
    centroids = [coords[0]]
    while len(centroids) < k:
        best_i, best_d = 0, -1.0
        for i, p in enumerate(coords):
            d = min(haversine_m(p[0], p[1], c[0], c[1]) for c in centroids)
            if d > best_d:
                best_i, best_d = i, d
        centroids.append(coords[best_i])
    labels = [0] * n
    for _ in range(iterations):
        changed = False
        for i, p in enumerate(coords):
            j = min(range(k), key=lambda c: haversine_m(p[0], p[1], centroids[c][0], centroids[c][1]))
            if j != labels[i]:
                labels[i] = j
                changed = True
        for c in range(k):
            members = [coords[i] for i in range(n) if labels[i] == c]
            if members:
                centroids[c] = (sum(m[0] for m in members) / len(members), sum(m[1] for m in members) / len(members))
        if not changed:
            break
    # Compact zone numbers in order of first appearance.
    remap: dict[int, int] = {}
    out = []
    for label in labels:
        if label not in remap:
            remap[label] = len(remap)
        out.append(remap[label])
    return out


def _osrm_order(start: tuple[float, float], stops: list[dict]) -> tuple[list[dict], float] | None:
    if not config.osrm_url:
        return None
    coords = [(start[1], start[0])] + [(s["lng"], s["lat"]) for s in stops]
    coord_text = ";".join(f"{lng:.6f},{lat:.6f}" for lng, lat in coords)
    url = (f"{config.osrm_url.rstrip('/')}/trip/v1/driving/{coord_text}"
           "?roundtrip=false&source=first&steps=false&overview=false")
    try:
        with urllib.request.urlopen(url, timeout=config.osrm_timeout_seconds) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        waypoints = data.get("waypoints") or []
        if len(waypoints) != len(coords):
            return None
        indexed = []
        for i, wp in enumerate(waypoints):
            if i == 0:
                continue
            indexed.append((int(wp.get("waypoint_index", i)), stops[i - 1]))
        indexed.sort(key=lambda pair: pair[0])
        distance_m = float((data.get("trips") or [{}])[0].get("distance", 0.0))
        return [s for _, s in indexed], round(distance_m / 1000.0, 2)
    except Exception as exc:  # noqa: BLE001
        log.info("OSRM unavailable, using straight-line order: %s", exc)
        return None


def build_route(db, collector) -> dict:
    s = get_settings(db)
    max_zones = max(1, int(s["route_max_zones"]))
    requests = (
        db.execute(
            select(PickupRequest).where(
                PickupRequest.assigned_collector_id == collector.id,
                PickupRequest.status.in_(("accepted", "code_issued")),
            )
        )
        .scalars()
        .all()
    )
    stops = [
        {
            "request_id": r.id,
            "lat": r.lat,
            "lng": r.lng,
            "status": r.status,
            "items": r.items,
            "area": {"district": None, "ward": None},
        }
        for r in requests
    ]
    if not stops:
        return {"engine": "none", "stop_count": 0, "zone_count": 0, "zones": [], "total_distance_km": 0.0}
    start = (collector.lat, collector.lng) if collector.lat is not None and collector.lng is not None else (stops[0]["lat"], stops[0]["lng"])
    k = max(1, min(max_zones, len(stops)))
    labels = kmeans_assign([(st["lat"], st["lng"]) for st in stops], k)
    zones = []
    total_km = 0.0
    engines = set()
    for zone_idx in range(k):
        zone_stops = [st for st, lab in zip(stops, labels) if lab == zone_idx]
        if not zone_stops:
            continue
        osrm = _osrm_order(start, zone_stops)
        if osrm is not None:
            ordered, dist_km = osrm
            engine = "osrm"
        else:
            ordered, dist_km = order_by_nearest(start, zone_stops)
            engine = "straight_line"
        engines.add(engine)
        zones.append({
            "zone": zone_idx + 1,
            "engine": engine,
            "distance_km": dist_km,
            "stops": [dict(st, sequence=i + 1) for i, st in enumerate(ordered)],
        })
        total_km += dist_km
    overall = "osrm" if engines == {"osrm"} else ("straight_line" if engines == {"straight_line"} else "mixed")
    return {
        "engine": overall,
        "stop_count": len(stops),
        "zone_count": len(zones),
        "max_zones": max_zones,
        "zones": zones,
        "total_distance_km": round(total_km, 2),
    }
