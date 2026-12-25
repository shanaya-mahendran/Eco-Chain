"""Environment driven configuration. Secrets come only from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value


@dataclass
class Config:
    app_env: str = "development"
    database_url: str = "sqlite:///./eco_dev.db"
    jwt_secret: str = "dev-insecure-jwt-secret-change-me"
    jwt_ttl_minutes: int = 60
    qr_private_key_pem: str | None = None
    qr_key_id: str = "eco-qr-1"
    osrm_url: str | None = None
    osrm_timeout_seconds: float = 3.0
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None
    report_hash_secret: str = "dev-insecure-report-hash"
    cors_origins: list[str] = field(default_factory=list)
    seed_demo: bool = False
    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    vapid_subject: str = "mailto:dev@example.invalid"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_production(self) -> bool:
        return self.app_env == "prod"


def load_config() -> Config:
    origins = _env("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001,http://localhost:3002") or ""
    cfg = Config(
        app_env=_env("APP_ENV", "development") or "development",
        database_url=_env("DATABASE_URL", "sqlite:///./eco_dev.db") or "sqlite:///./eco_dev.db",
        jwt_secret=_env("JWT_SECRET", "dev-insecure-jwt-secret-change-me") or "dev-insecure-jwt-secret-change-me",
        jwt_ttl_minutes=int(_env("JWT_TTL_MINUTES", "60") or "60"),
        qr_private_key_pem=(_env("QR_PRIVATE_KEY") or "").replace("\\n", "\n") or None,
        qr_key_id=_env("QR_KEY_ID", "eco-qr-1") or "eco-qr-1",
        osrm_url=_env("OSRM_URL"),
        osrm_timeout_seconds=float(_env("OSRM_TIMEOUT_SECONDS", "3") or "3"),
        supabase_url=_env("SUPABASE_URL"),
        supabase_jwt_secret=_env("SUPABASE_JWT_SECRET"),
        report_hash_secret=_env("REPORT_HASH_SECRET", "dev-insecure-report-hash") or "dev-insecure-report-hash",
        cors_origins=[o.strip() for o in origins.split(",") if o.strip()],
        seed_demo=(_env("SEED_DEMO", "false") or "false").lower() in ("1", "true", "yes"),
        vapid_public_key=_env("VAPID_PUBLIC_KEY"),
        vapid_private_key=_env("VAPID_PRIVATE_KEY"),
        vapid_subject=_env("VAPID_SUBJECT", "mailto:dev@example.invalid") or "mailto:dev@example.invalid",
    )
    if cfg.is_production:
        if cfg.jwt_secret.startswith(("change-me", "dev-insecure")):
            raise RuntimeError("JWT_SECRET must be set to a strong value in production")
        if cfg.jwt_secret.startswith("change-me") or not cfg.qr_private_key_pem:
            raise RuntimeError("QR_PRIVATE_KEY must be set in production")
    return cfg


config = load_config()
