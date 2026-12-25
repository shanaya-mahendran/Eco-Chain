"""Secrets hashing, tokens and signed QR codes."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature

from .config import config

log = logging.getLogger("eco.security")
PBKDF2_ITERATIONS = 200_000


# --- passwords, PINs, secrets -------------------------------------------------

def hash_secret(value: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_secret(value: str, stored: str | None) -> bool:
    if not stored or value is None:
        return False
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:  # noqa: BLE001
        return False


_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def gen_numeric(length: int) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(length))


def gen_code(length: int = 8) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def gen_sticker_code() -> str:
    """Random sticker ID only: no household data, no sequence."""
    return "EC1-" + gen_code(12)


def gen_recovery_code() -> str:
    return "-".join(gen_code(4) for _ in range(4))


# --- tokens -------------------------------------------------------------------

@dataclass
class Principal:
    role: str  # household | collector | yard | partner | brand | council | admin | system | public_flow | kiosk
    user_id: str | None = None
    display_name: str | None = None
    org_id: str | None = None
    yard_id: str | None = None
    partner_id: str | None = None
    staff_id: str | None = None

    @property
    def db_role(self) -> str:
        return self.role


SYSTEM_PRINCIPAL = Principal(role="system", user_id="system", display_name="system")
PUBLIC_PRINCIPAL = Principal(role="public_flow", user_id="", display_name="public")


def create_token(sub: str, role: str, ttl_minutes: float | None = None, **extra) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    ttl = config.jwt_ttl_minutes if ttl_minutes is None else ttl_minutes
    expires = now + timedelta(minutes=ttl)
    payload = {"sub": sub, "role": role, "iat": int(now.timestamp()), "exp": int(expires.timestamp()), "iss": "ecochain", **extra}
    return jwt.encode(payload, config.jwt_secret, algorithm="HS256"), expires


def decode_token(token: str) -> dict:
    """Decode a local token. Supabase tokens are handled in deps.py."""
    return jwt.decode(token, config.jwt_secret, algorithms=["HS256"], issuer="ecochain", options={"require": ["exp", "sub", "role"]})


# --- signed pickup QR (ES256 JWS compact) -------------------------------------

_qr_key = None


def qr_private_key():
    global _qr_key
    if _qr_key is None:
        if config.qr_private_key_pem:
            _qr_key = serialization.load_pem_private_key(config.qr_private_key_pem.encode("utf-8"), password=None)
        else:
            if config.is_production:
                raise RuntimeError("QR_PRIVATE_KEY must be set in production")
            log.warning("QR_PRIVATE_KEY is not set; using an ephemeral development key")
            _qr_key = ec.generate_private_key(ec.SECP256R1())
    return _qr_key


def reset_qr_key_cache() -> None:
    global _qr_key
    _qr_key = None


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_qr(claims: dict) -> str:
    header = {"alg": "ES256", "typ": "JWT", "kid": config.qr_key_id}
    signing_input = (
        _b64e(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        + "."
        + _b64e(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    )
    der = qr_private_key().sign(signing_input.encode("ascii"), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return signing_input + "." + _b64e(sig)


def public_jwk() -> dict:
    nums = qr_private_key().public_key().public_numbers()
    return {
        "kty": "EC",
        "crv": "P-256",
        "alg": "ES256",
        "use": "sig",
        "kid": config.qr_key_id,
        "x": _b64e(nums.x.to_bytes(32, "big")),
        "y": _b64e(nums.y.to_bytes(32, "big")),
    }


def verify_qr(token: str, now: datetime | None = None, check_expiry: bool = True) -> dict:
    """Verify signature and (optionally) expiry. Raises ValueError on any failure."""
    try:
        h_b64, p_b64, s_b64 = token.split(".")
        header = json.loads(_b64d(h_b64))
        claims = json.loads(_b64d(p_b64))
        sig = _b64d(s_b64)
    except Exception as exc:  # noqa: BLE001
        raise ValueError("malformed token") from exc
    if header.get("alg") != "ES256" or len(sig) != 64:
        raise ValueError("malformed token")
    der = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
    try:
        qr_private_key().public_key().verify(der, f"{h_b64}.{p_b64}".encode("ascii"), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature as exc:
        raise ValueError("bad signature") from exc
    if claims.get("typ") != "pickup":
        raise ValueError("wrong token type")
    if check_expiry:
        now = now or datetime.now(timezone.utc)
        exp = claims.get("exp")
        if not isinstance(exp, (int, float)) or now.timestamp() > exp:
            raise ValueError("expired")
    return claims
