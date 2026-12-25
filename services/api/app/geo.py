"""Distance helpers and Sri Lanka district lookup (no network needed)."""
from __future__ import annotations

import math

EARTH_RADIUS_M = 6_371_000.0

# Approximate district centres for assigning an area to a household location.
DISTRICT_CENTRES: dict[str, tuple[float, float]] = {
    "Ampara": (7.2912, 81.6728),
    "Anuradhapura": (8.3114, 80.4037),
    "Badulla": (6.9934, 81.0550),
    "Batticaloa": (7.7102, 81.6924),
    "Colombo": (6.9271, 79.8612),
    "Galle": (6.0535, 80.2210),
    "Gampaha": (7.0873, 79.9990),
    "Hambantota": (6.1241, 81.1185),
    "Jaffna": (9.6615, 80.0255),
    "Kalutara": (6.5854, 79.9607),
    "Kandy": (7.2906, 80.6337),
    "Kegalle": (7.2513, 80.3464),
    "Kilinochchi": (9.3803, 80.3770),
    "Kurunegala": (7.4863, 80.3623),
    "Mannar": (8.9810, 79.9044),
    "Matale": (7.4675, 80.6234),
    "Matara": (5.9549, 80.5550),
    "Monaragala": (6.8728, 81.3507),
    "Mullaitivu": (9.2671, 80.8142),
    "Nuwara Eliya": (6.9497, 80.7891),
    "Polonnaruwa": (7.9403, 80.9819),
    "Puttalam": (8.0362, 79.8283),
    "Ratnapura": (6.6828, 80.3992),
    "Trincomalee": (8.5874, 81.2152),
    "Vavuniya": (8.7514, 80.4971),
}


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def infer_district(lat: float, lng: float) -> str:
    best = min(DISTRICT_CENTRES.items(), key=lambda kv: haversine_m(lat, lng, kv[1][0], kv[1][1]))
    return best[0]


def order_by_nearest(start: tuple[float, float], stops: list[dict]) -> tuple[list[dict], float]:
    """Nearest-neighbour stop order and straight-line distance in km (fallback when OSRM is down)."""
    remaining = list(stops)
    ordered: list[dict] = []
    total = 0.0
    cur = start
    while remaining:
        nxt = min(remaining, key=lambda s: haversine_m(cur[0], cur[1], s["lat"], s["lng"]))
        d = haversine_m(cur[0], cur[1], nxt["lat"], nxt["lng"])
        total += d
        ordered.append(nxt)
        remaining.remove(nxt)
        cur = (nxt["lat"], nxt["lng"])
    return ordered, round(total / 1000.0, 2)
