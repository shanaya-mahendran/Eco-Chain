"""Runtime settings stored in the settings table with defaults from constants."""
from __future__ import annotations

from .constants import SETTING_DEFAULTS
from .models import Setting, utcnow


def get_setting(db, key: str):
    row = db.get(Setting, key)
    if row is not None:
        return row.value
    return SETTING_DEFAULTS.get(key)


def get_settings(db) -> dict:
    values = dict(SETTING_DEFAULTS)
    for row in db.query(Setting).all():
        values[row.key] = row.value
    return values


def set_setting(db, key: str, value, by: str | None = None) -> None:
    if key not in SETTING_DEFAULTS:
        raise KeyError(key)
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value, updated_at=utcnow(), updated_by=by))
    else:
        row.value = value
        row.updated_at = utcnow()
        row.updated_by = by
    db.flush()
