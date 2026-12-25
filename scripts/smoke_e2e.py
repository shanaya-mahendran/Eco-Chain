"""Live smoke test for a running API: sticker activation -> request -> match -> accept -> code -> QR verify -> credited.

Usage (API running on 127.0.0.1:8000 with SEED_DEMO=true):
    cd services/api && uv run python ../../scripts/smoke_e2e.py [STICKER_ID]

Uses only the Python standard library. Each run activates one unused DEMO sticker
(EC1-DEMO000001 .. EC1-DEMO000010), so pass a different sticker when you run it again.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

BASE = os.environ.get("API_BASE", "http://127.0.0.1:8000/api/v1")
PASSWORD = os.environ.get("DEMO_PASSWORD", "demo-pass-2026")


def call(method: str, path: str, body: dict | None = None, token: str | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{method} {path} -> HTTP {exc.code}: {exc.read().decode('utf-8')}")


def main() -> None:
    sticker = sys.argv[1] if len(sys.argv) > 1 else "EC1-DEMO000001"
    print("API:", BASE, "| sticker:", sticker)

    print("1. health:", call("GET", "/health"))

    collector_tokens = {}
    for i in range(1, 5):
        login = call("POST", "/auth/collector/login", {"username": f"demo.collector{i}", "password": PASSWORD})
        collector_tokens[login["display_name"]] = login["access_token"]
    print("2. collectors signed in:", len(collector_tokens))

    activation = call("POST", "/auth/sticker/activate", {
        "sticker_id": sticker, "language": "en", "lat": 6.9271, "lng": 79.8612,
        "ward": "Ward 12", "consent": True, "redemption_pin": "1234",
    })
    hh = activation["access_token"]
    print("3. household activated:", activation["sticker_id"], "| recovery code issued:", bool(activation.get("recovery_code")))

    request = call("POST", "/household/requests", {"items": [{"waste_type_code": "pet_bag", "bag_size": "medium", "bags": 2}]}, hh)
    rid = request["id"]
    print("4. pickup requested:", rid, "| status:", request["status"])

    collector_token = None
    for name, token in collector_tokens.items():
        offers = call("GET", "/collector/offers", token=token)["offers"]
        if any(o["request_id"] == rid for o in offers):
            collector_token = token
            print("5. offer received by:", name)
            break
    if collector_token is None:
        raise SystemExit("No collector received the offer (is the matching radius / availability changed?)")

    accepted = call("POST", f"/collector/offers/{rid}/accept", {}, collector_token)
    print("6. offer accepted:", accepted["status"])

    code = call("POST", f"/household/requests/{rid}/code", {}, hh)
    print("7. code issued: PIN", code["pin"], "| expires", code["expires_at"], "| QR parts:", len(code["qr_token"].split(".")))

    event = {
        "client_event_id": str(uuid.uuid4()), "method": "qr", "qr_token": code["qr_token"],
        "captured_at": datetime.now(timezone.utc).isoformat(), "lat": 6.9271, "lng": 79.8612, "accuracy_m": 8,
    }
    first = call("POST", "/collector/verifications/sync", {"events": [event]}, collector_token)["results"][0]
    print("8. verify (first sync):", {k: first[k] for k in ("status", "points", "duplicate", "reason")})
    second = call("POST", "/collector/verifications/sync", {"events": [event]}, collector_token)["results"][0]
    print("9. verify (same event id again):", {k: second[k] for k in ("status", "points", "duplicate")})

    points = call("GET", "/household/points", token=hh)
    print("10. household balance:", points["balance"], "| ledger entries:", len(points["entries"]))
    assert first["status"] == "credited" and first["points"] == 100, first
    assert second["duplicate"] is True and second["points"] == 100, second
    assert points["balance"] == 100, points
    print("SMOKE OK: 2 medium PET bags -> 100 points, duplicate event not credited twice.")


if __name__ == "__main__":
    main()
