"""Fail-closed Oracle Cloud production .env preflight validator for ReduceTaxPe.

Validates /etc/autoca/autoca.env BEFORE starting production services.
Never prints secret values (KEK, DB passwords, API keys) in stdout/stderr.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def parse_env_text(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def validate_env(env: dict[str, str], *, allow_public_bind: bool = False) -> list[str]:
    issues: list[str] = []
    host = env.get("AUTOCA_HOST", "")
    if not host:
        issues.append("AUTOCA_HOST is missing")
    elif host not in LOOPBACK_HOSTS and not allow_public_bind:
        issues.append("AUTOCA_HOST must stay loopback behind Nginx TLS (pass --allow-public-bind only with explicit review)")

    port_s = env.get("AUTOCA_PORT", "8795")
    if not port_s.isdigit() or not (1 <= int(port_s) <= 65535):
        issues.append("AUTOCA_PORT must be 1..65535")

    workers_s = env.get("AUTOCA_WORKERS", "4")
    if not workers_s.isdigit() or not (1 <= int(workers_s) <= 64):
        issues.append("AUTOCA_WORKERS must be 1..64")

    allowed = env.get("AUTOCA_ALLOWED_HOSTS", "")
    if not allowed or "REPLACE_" in allowed or ".invalid" in allowed.lower():
        issues.append("AUTOCA_ALLOWED_HOSTS contains placeholder or .invalid domain")

    kek = env.get("AUTOCA_KEK_HEX", "")
    if not HEX64_RE.fullmatch(kek):
        issues.append("AUTOCA_KEK_HEX must be exactly 64 hex chars (32 bytes)")
    elif len(set(kek.lower())) <= 2:
        issues.append("AUTOCA_KEK_HEX has dangerously low entropy")

    # External integration safety gates
    launch = env.get("LAUNCH_ENABLED", "false").lower() == "true"
    if launch:
        if not env.get("GRIEVANCE_EMAIL") or ".invalid" in env.get("GRIEVANCE_EMAIL", "").lower() or "placeholder" in env.get("GRIEVANCE_EMAIL", "").lower():
            issues.append("LAUNCH_ENABLED=true requires non-placeholder GRIEVANCE_EMAIL")
    if env.get("LIVE_FILING_ENABLED", "false").lower() == "true":
        if not env.get("CBDT_ERI_LICENSE_ID") or "REPLACE_" in env.get("CBDT_ERI_LICENSE_ID", ""):
            issues.append("LIVE_FILING_ENABLED=true requires real CBDT_ERI_LICENSE_ID")
    if env.get("LIVE_PAYMENTS_ENABLED", "false").lower() == "true":
        if not env.get("PG_KEY_ID") or not env.get("PG_WEBHOOK_SECRET") or "REPLACE_" in env.get("PG_KEY_ID", ""):
            issues.append("LIVE_PAYMENTS_ENABLED=true requires PG_KEY_ID and PG_WEBHOOK_SECRET")
    if env.get("WHATSAPP_ENABLED", "false").lower() == "true":
        if not env.get("WABA_TOKEN") or "REPLACE_" in env.get("WABA_TOKEN", ""):
            issues.append("WHATSAPP_ENABLED=true requires real WABA_TOKEN")

    db_host = env.get("TAXDESK_DB_HOST", "")
    if db_host and "REPLACE_" not in db_host:
        pw = env.get("TAXDESK_DB_PASSWORD", "")
        if len(pw) < 16 or "REPLACE_" in pw:
            issues.append("TAXDESK_DB_PASSWORD must be >= 16 chars and non-placeholder when TAXDESK_DB_HOST is set")

    return issues


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate ReduceTaxPe production env file without printing secrets.")
    ap.add_argument("env_file", type=Path, help="Path to env file (e.g. /etc/autoca/autoca.env)")
    ap.add_argument("--allow-public-bind", action="store_true", help="Allow non-loopback AUTOCA_HOST")
    args = ap.parse_args(argv)
    if not args.env_file.is_file():
        print(f"FAIL: env file not found: {args.env_file}", file=sys.stderr)
        return 2
    env = parse_env_text(args.env_file.read_text(encoding="utf-8"))
    issues = validate_env(env, allow_public_bind=args.allow_public_bind)
    if issues:
        print(f"FAIL: {len(issues)} issue(s) found:")
        for msg in issues:
            print(f"  - {msg}")
        return 1
    print("OK: env preflight passed (zero secrets printed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
