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
TAN_RE = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
KMS_PREFIXES = {
    "OCI_VAULT": "ocid1.key.",
    "AWS_KMS": "arn:aws:kms:",
    "GCP_KMS": "projects/",
}


def _is_real(env: dict[str, str], key: str) -> bool:
    val = str(env.get(key) or "").strip()
    if not val:
        return False
    up = val.upper()
    return not ("REPLACE_" in up or "PLACEHOLDER" in up or ".INVALID" in up)


def _flag(env: dict[str, str], key: str) -> bool:
    return str(env.get(key) or "false").strip().lower() == "true"


def parse_env_text(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        vs = v.strip()
        if len(vs) >= 2 and vs[0] == vs[-1] and vs[0] in ("'", '"'):
            vs = vs[1:-1].strip()
        else:
            vs = vs.split("#", 1)[0].strip()
        out[k.strip()] = vs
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

    if not _flag(env, "AUTOCA_TRUST_PROXY_IP"):
        issues.append("AUTOCA_TRUST_PROXY_IP must be true behind loopback Nginx so each user gets an isolated rate-limit bucket")

    allowed = env.get("AUTOCA_ALLOWED_HOSTS", "")
    if not allowed or "REPLACE_" in allowed or ".invalid" in allowed.lower():
        issues.append("AUTOCA_ALLOWED_HOSTS contains placeholder or .invalid domain")

    kek = env.get("AUTOCA_KEK_HEX", "")
    if not HEX64_RE.fullmatch(kek):
        issues.append("AUTOCA_KEK_HEX must be exactly 64 hex chars (32 bytes)")
    elif len(set(kek.lower())) <= 2:
        issues.append("AUTOCA_KEK_HEX has dangerously low entropy")

    # External integration safety gates (all 7 adapter slots + DPDP Grievance)
    if _flag(env, "LAUNCH_ENABLED"):
        g_email = env.get("GRIEVANCE_EMAIL", "")
        if not _is_real(env, "GRIEVANCE_EMAIL") or "@" not in g_email:
            issues.append("LAUNCH_ENABLED=true requires non-placeholder GRIEVANCE_EMAIL")
    if _flag(env, "LIVE_FILING_ENABLED"):
        if not _is_real(env, "CBDT_ERI_LICENSE_ID"):
            issues.append("LIVE_FILING_ENABLED=true requires real CBDT_ERI_LICENSE_ID")
        elif not env.get("CBDT_ERI_API_BASE_URL", "").startswith("https://") or not _is_real(env, "CBDT_ERI_API_BASE_URL"):
            issues.append("LIVE_FILING_ENABLED=true requires https:// CBDT_ERI_API_BASE_URL")
        elif not _is_real(env, "CBDT_ERI_CERT_PATH"):
            issues.append("LIVE_FILING_ENABLED=true requires real CBDT_ERI_CERT_PATH")
    if _flag(env, "LIVE_GST_FILING_ENABLED"):
        if not all(_is_real(env, k) for k in ("GSP_PROVIDER", "GSP_CLIENT_ID", "GSP_CLIENT_SECRET", "GSP_BASE_URL")):
            issues.append("LIVE_GST_FILING_ENABLED=true requires real GSP_PROVIDER/CLIENT_ID/CLIENT_SECRET/BASE_URL")
        elif not env.get("GSP_BASE_URL", "").startswith("https://"):
            issues.append("LIVE_GST_FILING_ENABLED=true requires https:// GSP_BASE_URL")
    if _flag(env, "LIVE_TDS_FILING_ENABLED"):
        if not all(_is_real(env, k) for k in ("TRACES_TAN", "TRACES_USER", "TRACES_API_KEY")):
            issues.append("LIVE_TDS_FILING_ENABLED=true requires real TRACES_TAN/USER/API_KEY")
        elif not TAN_RE.match(env.get("TRACES_TAN", "").strip().upper()):
            issues.append("LIVE_TDS_FILING_ENABLED=true requires valid Indian TAN format in TRACES_TAN")
    if _flag(env, "LIVE_PAYMENTS_ENABLED"):
        if not all(_is_real(env, k) for k in ("PG_KEY_ID", "PG_KEY_SECRET", "PG_WEBHOOK_SECRET")):
            issues.append("LIVE_PAYMENTS_ENABLED=true requires real PG_KEY_ID, PG_KEY_SECRET, and PG_WEBHOOK_SECRET")
    if _flag(env, "WHATSAPP_ENABLED"):
        if not all(_is_real(env, k) for k in ("WABA_PHONE_NUMBER_ID", "WABA_TOKEN")):
            issues.append("WHATSAPP_ENABLED=true requires real WABA_PHONE_NUMBER_ID and WABA_TOKEN")
        elif not env.get("WABA_PHONE_NUMBER_ID", "").strip().isdigit():
            issues.append("WHATSAPP_ENABLED=true requires digits-only WABA_PHONE_NUMBER_ID")
    if _flag(env, "SMTP_ENABLED"):
        sp = env.get("SMTP_PORT", "").strip()
        if not all(_is_real(env, k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM")) or "@" not in env.get("SMTP_FROM", ""):
            issues.append("SMTP_ENABLED=true requires real SMTP_HOST/USER/PASSWORD and valid SMTP_FROM")
        elif not sp.isdigit() or not (1 <= int(sp) <= 65535):
            issues.append("SMTP_ENABLED=true requires SMTP_PORT in 1..65535")
    if _flag(env, "CLOUD_KMS_ENABLED"):
        kprov = env.get("KMS_PROVIDER", "").strip().upper()
        kuri = env.get("KMS_KEY_URI", "").strip()
        pref = KMS_PREFIXES.get(kprov)
        if not _is_real(env, "KMS_KEY_URI") or pref is None or not kuri.startswith(pref):
            issues.append("CLOUD_KMS_ENABLED=true requires valid KMS_PROVIDER and matching KMS_KEY_URI prefix")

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
