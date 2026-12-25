"""Request and response schemas (Pydantic v2). Inputs forbid extra fields."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Language = Literal["en", "si", "ta"]
BagSize = Literal["small", "medium", "large"]
VehicleType = Literal["foot", "bike", "handcart", "three_wheeler", "van"]
RoleName = Literal["admin", "yard", "brand", "council", "partner"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OpenModel(BaseModel):
    model_config = ConfigDict(extra="allow")


# --- auth ---------------------------------------------------------------------

class StickerActivateIn(StrictModel):
    sticker_id: str = Field(min_length=6, max_length=32)
    language: Language = "en"
    lat: float = Field(ge=5.8, le=10.05)
    lng: float = Field(ge=79.5, le=82.0)
    ward: str | None = Field(default=None, max_length=60)
    consent: bool
    redemption_pin: str = Field(pattern=r"^\d{4}$")

    @field_validator("consent")
    @classmethod
    def _consent(cls, value: bool) -> bool:
        if not value:
            raise ValueError("consent to anonymised data use is required")
        return value


class HouseholdLoginIn(StrictModel):
    sticker_id: str = Field(min_length=6, max_length=32)
    recovery_code: str = Field(min_length=4, max_length=64)


class LoginIn(StrictModel):
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=4, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    role: str
    display_name: str | None = None
    household_id: str | None = None
    sticker_id: str | None = None


class ActivationOut(TokenOut):
    household_id: str
    recovery_code: str


# --- household ----------------------------------------------------------------

class RequestItemIn(StrictModel):
    waste_type_code: str = Field(min_length=2, max_length=32)
    bag_size: BagSize
    bags: int = Field(ge=1, le=20)


class PickupRequestIn(StrictModel):
    items: list[RequestItemIn] = Field(min_length=1, max_length=5)


class HouseholdUpdateIn(StrictModel):
    language: Language | None = None
    ward: str | None = Field(default=None, max_length=60)
    lat: float | None = Field(default=None, ge=5.8, le=10.05)
    lng: float | None = Field(default=None, ge=79.5, le=82.0)


class VoucherCreateIn(StrictModel):
    partner_id: str = Field(min_length=8, max_length=36)
    points_cost: int = Field(ge=1, le=100_000)


# --- collector ----------------------------------------------------------------

class VerificationEventIn(StrictModel):
    client_event_id: str = Field(min_length=8, max_length=64)
    method: Literal["qr", "pin", "sticker"]
    qr_token: str | None = Field(default=None, max_length=4096)
    pin: str | None = Field(default=None, pattern=r"^\d{4}$")
    sticker_id: str | None = Field(default=None, max_length=32)
    captured_at: datetime
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=100_000)
    device_clock_offset_s: float | None = None
    items: list[RequestItemIn] | None = Field(default=None, max_length=5)

    @model_validator(mode="after")
    def _check_method_fields(self):
        if self.method == "qr" and not self.qr_token:
            raise ValueError("qr_token is required for method qr")
        if self.method == "pin" and not self.pin:
            raise ValueError("pin is required for method pin")
        if self.method == "sticker":
            if not self.sticker_id:
                raise ValueError("sticker_id is required for method sticker")
            if not self.items:
                raise ValueError("items are required for method sticker")
        return self


class VerifySyncIn(StrictModel):
    events: list[VerificationEventIn] = Field(min_length=1, max_length=50)


class CollectorSelfUpdateIn(StrictModel):
    available: bool | None = None
    lat: float | None = Field(default=None, ge=5.8, le=10.05)
    lng: float | None = Field(default=None, ge=79.5, le=82.0)


class SaleCreateIn(StrictModel):
    yard_id: str = Field(min_length=8, max_length=36)
    waste_type_code: str = Field(min_length=2, max_length=32)
    estimated_kg: float = Field(gt=0, le=500)
    note: str | None = Field(default=None, max_length=200)


class WeightIn(StrictModel):
    weight_kg: float = Field(gt=0, le=1000)


class DisputeIn(StrictModel):
    reason: str = Field(min_length=2, max_length=300)


class ResolveIn(StrictModel):
    weight_kg: float = Field(gt=0, le=1000)
    note: str | None = Field(default=None, max_length=300)


# --- market / partner ---------------------------------------------------------

class PriceItemIn(StrictModel):
    waste_type_code: str = Field(min_length=2, max_length=32)
    price_per_kg: float = Field(gt=0, le=10_000)


class PricePublishIn(StrictModel):
    prices: list[PriceItemIn] = Field(min_length=1, max_length=10)
    confirm: bool = False


class VoucherCodeIn(StrictModel):
    code: str = Field(min_length=4, max_length=16)


# --- admin --------------------------------------------------------------------

class AdminDecisionIn(StrictModel):
    decision: Literal["release", "reject"]
    note: str | None = Field(default=None, max_length=300)


class CollectorCreateIn(StrictModel):
    username: str = Field(pattern=r"^[a-z0-9._-]{3,40}$")
    password: str = Field(min_length=8, max_length=200)
    display_name: str = Field(min_length=2, max_length=80)
    vehicle_type: VehicleType = "handcart"
    capacity_kg: float = Field(default=50, ge=5, le=2000)
    district: str = Field(min_length=2, max_length=40)
    lat: float | None = Field(default=None, ge=5.8, le=10.05)
    lng: float | None = Field(default=None, ge=79.5, le=82.0)


class CollectorUpdateIn(StrictModel):
    active: bool | None = None
    available: bool | None = None
    vehicle_type: VehicleType | None = None
    capacity_kg: float | None = Field(default=None, ge=5, le=2000)
    district: str | None = Field(default=None, min_length=2, max_length=40)
    lat: float | None = Field(default=None, ge=5.8, le=10.05)
    lng: float | None = Field(default=None, ge=79.5, le=82.0)


class RateCreateIn(StrictModel):
    waste_type_code: str = Field(min_length=2, max_length=32)
    points_per_unit: int = Field(ge=0, le=100_000)
    effective_from: date
    estimated_kg_per_unit: float | None = Field(default=None, gt=0, le=100)


class SettingsUpdateIn(StrictModel):
    values: dict[str, Any] = Field(min_length=1)


class StickersGenerateIn(StrictModel):
    count: int = Field(ge=1, le=200)


# --- kiosk --------------------------------------------------------------------

class KioskLoginIn(StrictModel):
    sticker_id: str = Field(min_length=6, max_length=32)
    redemption_pin: str = Field(pattern=r"^\d{4}$")


class KioskVoucherIn(KioskLoginIn):
    partner_id: str = Field(min_length=8, max_length=36)
    points_cost: int = Field(ge=1, le=100_000)


# --- outputs ------------------------------------------------------------------

class WasteTypeOut(BaseModel):
    code: str
    name: str
    category: str
    unit_label: str
    points_per_unit: int
    estimated_kg_per_unit: float
    effective_from: date


class CodeOut(BaseModel):
    request_id: str
    code_id: str
    pin: str
    qr_token: str
    issued_at: datetime
    expires_at: datetime
    collector_display_name: str | None = None
    collector_vehicle: str | None = None


class VerifyResultOut(BaseModel):
    client_event_id: str
    status: str
    duplicate: bool = False
    reason: str | None = None
    reasons: list[str] = []
    points: int = 0
    balance: int | None = None
    request_id: str | None = None
    transaction_id: str | None = None
    message: str


class VerifySyncOut(BaseModel):
    results: list[VerifyResultOut]


class VoucherOut(BaseModel):
    id: str
    code: str
    partner_id: str
    partner_name: str | None = None
    points_cost: int
    value_lkr: float
    status: str
    created_at: datetime
    expires_at: datetime
    redeemed_at: datetime | None = None


class VoucherRedeemOut(BaseModel):
    voucher_id: str
    status: str
    value_lkr: float
    points_cost: int
    settlement_id: str


class LedgerEntryOut(BaseModel):
    id: str
    entry_type: str
    points: int
    note: str | None = None
    created_at: datetime
    voucher_id: str | None = None
    transaction_id: str | None = None


class MessageOut(BaseModel):
    message: str


class PushSubscribeIn(StrictModel):
    endpoint: str = Field(min_length=10, max_length=2000)
    p256dh: str = Field(min_length=10, max_length=500)
    auth: str = Field(min_length=4, max_length=200)
