"""Shared constants: states, roles, defaults."""
from __future__ import annotations

from datetime import timedelta, timezone
from zoneinfo import ZoneInfo

COLOMBO = ZoneInfo("Asia/Colombo")
UTC = timezone.utc

# Pickup request states (the full set from the product rules).
REQUEST_STATES = (
    "requested",
    "offered",
    "accepted",
    "code_issued",
    "verified",
    "credited",
    "cancelled",
    "expired",
    "held",
    "rejected",
)
# States that occupy the household's one-request-per-day slot.
DAY_BLOCKING_STATES = ("requested", "offered", "accepted", "code_issued", "verified", "credited", "held")
# States from which the household may still cancel.
CANCELLABLE_STATES = ("requested", "offered", "accepted")
# Active pickup states that need a collector visit.
OPEN_ASSIGNED_STATES = ("accepted", "code_issued")

ROLES = ("household", "collector", "yard", "partner", "brand", "council", "admin")

BAG_SIZE_FACTOR = {"small": 0.5, "medium": 1.0, "large": 2.0}

# Effective-dated points rates (units x rate). Seeded as clearly marked DEMO data.
DEFAULT_WASTE_TYPES = [
    # code, category, name, unit label, estimated kg per unit, points per unit
    ("pet_bag", "plastic", "PET plastic bag", "bag", 3.0, 50),
    ("hdpe_bag", "plastic", "HDPE plastic bag", "bag", 2.0, 40),
    ("rigid_bag", "plastic", "Rigid plastic bag", "bag", 3.0, 30),
    ("mixed_bag", "mixed", "Mixed recycling bag", "bag", 2.5, 20),
    ("glass_bag", "glass", "Glass bottle bag", "bag", 4.0, 25),
    ("metal_bag", "metal", "Metal can bag", "bag", 5.0, 60),
    ("paper_bag", "paper", "Paper and card bag", "bag", 2.0, 15),
]

SETTING_DEFAULTS: dict[str, object] = {
    "matching_radius_m": 3000.0,
    "radius_widen_factor": 2.0,
    "require_same_district": True,
    "offer_timeout_minutes": 5.0,
    "code_ttl_minutes": 15.0,
    "pin_max_attempts": 5,
    "verify_max_distance_m": 150.0,
    "sticker_max_distance_m": 100.0,
    "sync_gap_max_hours": 8.0,
    "clock_drift_max_minutes": 30.0,
    "volume_max_units": 40.0,
    "impossible_travel_kmh": 120.0,
    "repeated_pair_window_days": 7,
    "repeated_pair_max": 4,
    "commission_rate": 0.03,
    "commission_min": 0.02,
    "commission_max": 0.05,
    "price_change_alert_pct": 0.30,
    "suppression_min_households": 5,
    "points_value_lkr": 1.0,
    "voucher_presets": [100, 250, 500],
    "voucher_expiry_days": 30,
    "route_max_zones": 3,
    "redemption_pin_max_attempts": 5,
    "redemption_pin_lock_minutes": 15,
}

ROUND = timedelta(seconds=1)
