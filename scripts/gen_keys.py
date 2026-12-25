#!/usr/bin/env python
"""Generate an EC P-256 key for signing pickup QR codes and print it as a .env line.

Usage: cd services/api && uv run python ../../scripts/gen_keys.py
Paste the output into .env as QR_PRIVATE_KEY. Keep it secret.
"""
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

key = ec.generate_private_key(ec.SECP256R1())
pem = key.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode("ascii")
print("QR_PRIVATE_KEY=" + pem.replace("\n", "\\n"))
