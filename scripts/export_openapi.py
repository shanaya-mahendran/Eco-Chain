#!/usr/bin/env python
"""Export the OpenAPI schema to packages/api-client/openapi.json, or check it is current.

Usage: python scripts/export_openapi.py [--check]
Run with the API environment (e.g. cd services/api && uv run python ../../scripts/export_openapi.py).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SEED_DEMO", "false")

from app.main import app  # noqa: E402

target = ROOT / "packages" / "api-client" / "openapi.json"
text = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"

if "--check" in sys.argv:
    current = target.read_text(encoding="utf-8") if target.exists() else ""
    if current != text:
        print("openapi.json is out of date. Run: python scripts/export_openapi.py")
        sys.exit(1)
    print("openapi.json is up to date")
else:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print("wrote", target.relative_to(ROOT))
