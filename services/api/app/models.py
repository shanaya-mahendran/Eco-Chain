"""SQLAlchemy models. Portable between PostgreSQL (migrations in db/) and SQLite (tests/dev)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy import event
from sqlalchemy.orm import DeclarativeBase


def uid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Always store UTC. Returns timezone-aware UTC datetimes on every dialect."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):  # noqa: ANN001
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone(timezone.utc)
        if dialect.name == "sqlite":
            return value.replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):  # noqa: ANN001
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    pass


class Organisation(Base):
    __tablename__ = "organisations"
    id = Column(String(36), primary_key=True, default=uid)
    name = Column(Text, nullable=False)
    type = Column(String(20), nullable=False)
    district = Column(Text)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)


class StaffUser(Base):
    __tablename__ = "staff_users"
    id = Column(String(36), primary_key=True, default=uid)
    org_id = Column(String(36), ForeignKey("organisations.id"))
    yard_id = Column(String(36))
    partner_id = Column(String(36))
    username = Column(String(80), nullable=False, unique=True)
    email = Column(String(160), nullable=False, unique=True)
    password_hash = Column(Text, nullable=False)
    role = Column(String(20), nullable=False)
    display_name = Column(Text, nullable=False)
    active = Column(Boolean, nullable=False, default=True)
    supabase_user_id = Column(String(64), unique=True)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)


class Collector(Base):
    __tablename__ = "collectors"
    id = Column(String(36), primary_key=True, default=uid)
    username = Column(String(80), nullable=False, unique=True)
    email = Column(String(160), nullable=False, unique=True)
    password_hash = Column(Text, nullable=False)
    display_name = Column(Text, nullable=False)
    vehicle_type = Column(String(20), nullable=False, default="handcart")
    capacity_kg = Column(Float, nullable=False, default=50.0)
    district = Column(Text, nullable=False)
    lat = Column(Float)
    lng = Column(Float)
    active = Column(Boolean, nullable=False, default=True)
    available = Column(Boolean, nullable=False, default=False)
    supabase_user_id = Column(String(64), unique=True)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)
    updated_at = Column(UTCDateTime, nullable=False, default=utcnow, onupdate=utcnow)


class Household(Base):
    """No name, phone number or email by design."""

    __tablename__ = "households"
    id = Column(String(36), primary_key=True, default=uid)
    status = Column(String(16), nullable=False, default="active")
    language = Column(String(5), nullable=False, default="en")
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    district = Column(Text, nullable=False)
    ward = Column(Text, nullable=False, default="Unspecified")
    recovery_code_hash = Column(Text, nullable=False)
    redemption_pin_hash = Column(Text, nullable=False)
    pin_failures = Column(Integer, nullable=False, default=0)
    pin_locked_until = Column(UTCDateTime)
    consent_at = Column(UTCDateTime, nullable=False, default=utcnow)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)
    updated_at = Column(UTCDateTime, nullable=False, default=utcnow, onupdate=utcnow)


class QrSticker(Base):
    __tablename__ = "qr_stickers"
    id = Column(String(36), primary_key=True, default=uid)
    code = Column(String(32), nullable=False, unique=True)
    household_id = Column(String(36), ForeignKey("households.id"))
    status = Column(String(12), nullable=False, default="unused")
    activated_at = Column(UTCDateTime)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)


class WasteType(Base):
    __tablename__ = "waste_types"
    __table_args__ = (UniqueConstraint("code", "effective_from", name="uq_waste_code_from"),)
    id = Column(String(36), primary_key=True, default=uid)
    code = Column(String(32), nullable=False)
    category = Column(String(16), nullable=False)
    name_en = Column(Text, nullable=False)
    unit_label = Column(Text, nullable=False, default="bag")
    estimated_kg_per_unit = Column(Float, nullable=False)
    points_per_unit = Column(Integer, nullable=False)
    effective_from = Column(Date, nullable=False)
    effective_to = Column(Date)
    active = Column(Boolean, nullable=False, default=True)


class PickupRequest(Base):
    __tablename__ = "pickup_requests"
    __table_args__ = (
        Index(
            "uq_household_request_day",
            "household_id",
            "local_date",
            unique=True,
            sqlite_where=text("status NOT IN ('cancelled','expired','rejected')"),
            postgresql_where=text("status NOT IN ('cancelled','expired','rejected')"),
        ),
    )
    id = Column(String(36), primary_key=True, default=uid)
    household_id = Column(String(36), ForeignKey("households.id"), nullable=False)
    status = Column(String(16), nullable=False, default="requested")
    local_date = Column(Date, nullable=False)
    requested_at = Column(UTCDateTime, nullable=False, default=utcnow)
    offered_collector_id = Column(String(36), ForeignKey("collectors.id"))
    offered_at = Column(UTCDateTime)
    offer_expires_at = Column(UTCDateTime)
    declined_collector_ids = Column(JSON, nullable=False, default=list)
    widen_level = Column(Integer, nullable=False, default=0)
    assigned_collector_id = Column(String(36), ForeignKey("collectors.id"))
    accepted_at = Column(UTCDateTime)
    code_issued_at = Column(UTCDateTime)
    verified_at = Column(UTCDateTime)
    completed_at = Column(UTCDateTime)
    cancelled_at = Column(UTCDateTime)
    expired_at = Column(UTCDateTime)
    reject_reason = Column(Text)
    items = Column(JSON, nullable=False)
    area_district = Column(Text)
    area_ward = Column(Text)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)


class VerificationCode(Base):
    __tablename__ = "verification_codes"
    id = Column(String(36), primary_key=True, default=uid)
    request_id = Column(String(36), ForeignKey("pickup_requests.id"), nullable=False)
    collector_id = Column(String(36), ForeignKey("collectors.id"), nullable=False)
    pin_hash = Column(Text, nullable=False)
    issued_at = Column(UTCDateTime, nullable=False)
    expires_at = Column(UTCDateTime, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    locked = Column(Boolean, nullable=False, default=False)
    used_at = Column(UTCDateTime)
    invalidated_at = Column(UTCDateTime)


class Transaction(Base):
    __tablename__ = "transactions"
    id = Column(String(36), primary_key=True, default=uid)
    request_id = Column(String(36), ForeignKey("pickup_requests.id"))
    household_id = Column(String(36), ForeignKey("households.id"), nullable=False)
    collector_id = Column(String(36), ForeignKey("collectors.id"), nullable=False)
    method = Column(String(8), nullable=False)
    client_event_id = Column(String(64), nullable=False, unique=True)
    status = Column(String(10), nullable=False)
    captured_at = Column(UTCDateTime, nullable=False)
    received_at = Column(UTCDateTime, nullable=False, default=utcnow)
    lat = Column(Float)
    lng = Column(Float)
    accuracy_m = Column(Float)
    distance_m = Column(Float)
    sticker_id = Column(String(36), ForeignKey("qr_stickers.id"))
    code_id = Column(String(36), ForeignKey("verification_codes.id"))
    fraud_reasons = Column(JSON, nullable=False, default=list)
    reason = Column(Text)
    points_awarded = Column(Integer, nullable=False, default=0)
    reviewed_by = Column(String(36))
    reviewed_at = Column(UTCDateTime)
    review_note = Column(Text)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)


class TransactionItem(Base):
    __tablename__ = "transaction_items"
    id = Column(String(36), primary_key=True, default=uid)
    transaction_id = Column(String(36), ForeignKey("transactions.id"), nullable=False)
    waste_type_id = Column(String(36), ForeignKey("waste_types.id"), nullable=False)
    bag_size = Column(String(8), nullable=False)
    bags = Column(Integer, nullable=False)
    units = Column(Float, nullable=False)
    estimated_kg = Column(Float, nullable=False)
    points = Column(Integer, nullable=False)


class PointsLedger(Base):
    """Append-only. Balance = SUM(points)."""

    __tablename__ = "points_ledger"
    id = Column(String(36), primary_key=True, default=uid)
    household_id = Column(String(36), ForeignKey("households.id"), nullable=False)
    entry_type = Column(String(12), nullable=False)
    points = Column(Integer, nullable=False)
    transaction_id = Column(String(36), ForeignKey("transactions.id"))
    voucher_id = Column(String(36))
    note = Column(Text)
    created_by = Column(String(80))
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)


class ScrapYard(Base):
    __tablename__ = "scrap_yards"
    id = Column(String(36), primary_key=True, default=uid)
    name = Column(Text, nullable=False)
    district = Column(Text, nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    accepted_materials = Column(JSON, nullable=False, default=list)
    commission_rate = Column(Float)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)


class DailyPrice(Base):
    __tablename__ = "daily_prices"
    __table_args__ = (UniqueConstraint("yard_id", "waste_type_id", "effective_date", name="uq_yard_material_day"),)
    id = Column(String(36), primary_key=True, default=uid)
    yard_id = Column(String(36), ForeignKey("scrap_yards.id"), nullable=False)
    waste_type_id = Column(String(36), ForeignKey("waste_types.id"), nullable=False)
    price_per_kg = Column(Float, nullable=False)
    effective_date = Column(Date, nullable=False)
    published_at = Column(UTCDateTime, nullable=False, default=utcnow)
    published_by = Column(String(36))


class Sale(Base):
    __tablename__ = "sales"
    id = Column(String(36), primary_key=True, default=uid)
    collector_id = Column(String(36), ForeignKey("collectors.id"), nullable=False)
    yard_id = Column(String(36), ForeignKey("scrap_yards.id"), nullable=False)
    waste_type_id = Column(String(36), ForeignKey("waste_types.id"), nullable=False)
    estimated_kg = Column(Float, nullable=False)
    weight_kg = Column(Float)
    price_per_kg = Column(Float)
    value = Column(Float)
    status = Column(String(10), nullable=False, default="pending")
    note = Column(Text)
    dispute_reason = Column(Text)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)
    confirmed_at = Column(UTCDateTime)
    confirmed_by = Column(String(36))


class Commission(Base):
    __tablename__ = "commissions"
    id = Column(String(36), primary_key=True, default=uid)
    sale_id = Column(String(36), ForeignKey("sales.id"), nullable=False, unique=True)
    rate = Column(Float, nullable=False)
    amount = Column(Float, nullable=False)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)


class Partner(Base):
    __tablename__ = "partners"
    id = Column(String(36), primary_key=True, default=uid)
    name = Column(Text, nullable=False)
    district = Column(Text, nullable=False)
    address = Column(Text)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)


class Settlement(Base):
    __tablename__ = "settlements"
    id = Column(String(36), primary_key=True, default=uid)
    partner_id = Column(String(36), ForeignKey("partners.id"), nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    total_amount = Column(Float, nullable=False, default=0.0)
    status = Column(String(10), nullable=False, default="pending")
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)
    paid_at = Column(UTCDateTime)


class Voucher(Base):
    __tablename__ = "vouchers"
    id = Column(String(36), primary_key=True, default=uid)
    household_id = Column(String(36), ForeignKey("households.id"), nullable=False)
    partner_id = Column(String(36), ForeignKey("partners.id"), nullable=False)
    points_cost = Column(Integer, nullable=False)
    code = Column(String(16), nullable=False, unique=True)
    status = Column(String(10), nullable=False, default="active")
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)
    expires_at = Column(UTCDateTime, nullable=False)
    redeemed_at = Column(UTCDateTime)
    redeemed_by = Column(String(36))
    hold_ledger_id = Column(String(36))
    settlement_id = Column(String(36), ForeignKey("settlements.id"))


class FraudFlag(Base):
    __tablename__ = "fraud_flags"
    id = Column(String(36), primary_key=True, default=uid)
    transaction_id = Column(String(36), ForeignKey("transactions.id"))
    household_id = Column(String(36))
    collector_id = Column(String(36))
    rule = Column(String(64), nullable=False)
    detail = Column(JSON, nullable=False, default=dict)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)
    resolved_at = Column(UTCDateTime)
    resolved_by = Column(String(36))
    outcome = Column(String(16))


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(String(36), primary_key=True, default=uid)
    actor_type = Column(String(16), nullable=False)
    actor_id = Column(String(64))
    action = Column(String(64), nullable=False)
    entity_type = Column(String(32))
    entity_id = Column(String(64))
    detail = Column(JSON, nullable=False, default=dict)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)


class Setting(Base):
    __tablename__ = "settings"
    key = Column(String(64), primary_key=True)
    value = Column(JSON, nullable=False)
    updated_at = Column(UTCDateTime, nullable=False, default=utcnow)
    updated_by = Column(String(64))


# Append-only guards for SQLite (Postgres uses triggers and revoked grants in db/migrations).
@event.listens_for(PointsLedger, "before_update")
@event.listens_for(PointsLedger, "before_delete")
def _ledger_is_append_only(mapper, connection, target):  # noqa: ANN001
    raise ValueError("points_ledger is append-only")


@event.listens_for(AuditLog, "before_update")
@event.listens_for(AuditLog, "before_delete")
def _audit_is_append_only(mapper, connection, target):  # noqa: ANN001
    raise ValueError("audit_log is append-only")


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"
    __table_args__ = (UniqueConstraint("actor_type", "actor_id", "endpoint", name="uq_push_target"),)
    id = Column(String(36), primary_key=True, default=uid)
    actor_type = Column(String(16), nullable=False)
    actor_id = Column(String(36), nullable=False)
    endpoint = Column(Text, nullable=False)
    p256dh = Column(Text, nullable=False)
    auth = Column(Text, nullable=False)
    created_at = Column(UTCDateTime, nullable=False, default=utcnow)
