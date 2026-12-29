#!/usr/bin/env bash
set -euo pipefail
# Zero-PII health probe for AutoCA / TaxDesk backend (systemd / OCI load balancer check).
# Usage: healthcheck.sh [base_url]

BASE_URL="${1:-http://127.0.0.1:8795}"

python3 -I -B - "$BASE_URL" <<'PY'
import json, sys, urllib.request

base = sys.argv[1].rstrip("/")
if not base.startswith(("http://", "https://")):
    raise SystemExit("UNHEALTHY invalid scheme; http:// or https:// required")
for path in ("/ready", "/api/v2/stats"):
    with urllib.request.urlopen(base + path, timeout=5) as resp:
        if resp.status != 200:
            raise SystemExit(f"UNHEALTHY {path} HTTP {resp.status}")
        raw = resp.read()
        if path == "/api/v2/stats":
            doc = json.loads(raw.decode("utf-8"))
            if "engines" not in doc:
                raise SystemExit("UNHEALTHY /api/v2/stats missing engines")
print(f"HEALTH_OK {base}")
PY
