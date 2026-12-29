#!/usr/bin/env bash
# ReduceTaxPe one-command Oracle Cloud (OCI) preflight + PWA icon build + compose boot.
# Usage:
#   ./autoca/deploy/oci_preflight_and_boot.sh /etc/autoca/autoca.env           # real OCI boot
#   ./autoca/deploy/oci_preflight_and_boot.sh --dry-run /path/to/test.env      # local validation only
set -euo pipefail

DRY_RUN=0
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=1
  shift
fi

ENV_FILE="${1:-/etc/autoca/autoca.env}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

echo "[1/4] Validating environment file permissions & schema (zero secrets printed)..."
if [[ -L "${ENV_FILE}" ]]; then
  echo "ERROR: env file must not be a symlink: ${ENV_FILE}" >&2
  exit 1
fi
if [[ "${DRY_RUN}" -eq 0 ]]; then
  if [[ ! -f "${ENV_FILE}" ]]; then
    echo "ERROR: env file not found: ${ENV_FILE}" >&2
    exit 1
  fi
  ENV_PERM="$(stat -c '%a' "${ENV_FILE}")"
  if [[ "${ENV_PERM}" != "600" && "${ENV_PERM}" != "400" ]]; then
    echo "ERROR: insecure permissions (${ENV_PERM}) on ${ENV_FILE}; run chmod 600 ${ENV_FILE}" >&2
    exit 1
  fi
fi
python3 -I -B "${REPO_ROOT}/autoca/deploy/env_check.py" "${ENV_FILE}"
python3 -I -B "${REPO_ROOT}/autoca/deploy/external_launch_readiness.py" "${ENV_FILE}" >/dev/null || {
  echo "ERROR: external_launch_readiness.py failed (check /etc/autoca/autoca.env)" >&2
  exit 1
}

echo "[2/4] Generating Play Store TWA / PWA PNG icons (192, 512, maskable-512)..."
python3 -I -B "${REPO_ROOT}/autoca/deploy/generate_pwa_icons.py" --out-dir "${REPO_ROOT}/autoca/web"

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "[3/4] DRY-RUN: verifying bash syntax, compose base & prod overlay presence..."
  test -f "${REPO_ROOT}/autoca/deploy/docker-compose.yml"
  test -f "${REPO_ROOT}/autoca/deploy/docker-compose.prod.yml"
  test -f "${REPO_ROOT}/autoca/deploy/post_deploy_smoke.py"
  echo "[4/4] DRY-RUN OK — ready to boot on OCI VM once real credentials are in ${ENV_FILE}."
  exit 0
fi

echo "[3/4] Building & starting hardened non-root container via Docker Compose (prod env overlay)..."
AUTOCA_ENV_FILE="${ENV_FILE}" docker compose \
  -f "${REPO_ROOT}/autoca/deploy/docker-compose.yml" \
  -f "${REPO_ROOT}/autoca/deploy/docker-compose.prod.yml" \
  up -d --build

APP_PORT="$(python3 -I -B -c '
import re, sys
val = "8795"
with open(sys.argv[1], "r", encoding="utf-8") as fh:
    for raw in fh:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        m = re.match(r"^AUTOCA_PORT\s*=\s*(.+)$", line)
        if not m:
            continue
        v = m.group(1).strip()
        if (len(v) >= 2 and v[0] == v[-1] and v[0] in "\"\x27"):
            v = v[1:-1].strip()
        else:
            v = v.split("#", 1)[0].strip()
        if v.isdigit() and 1 <= int(v) <= 65535:
            val = v
        else:
            raise SystemExit(f"ERROR: invalid AUTOCA_PORT in env file: {v!r}")
print(val)
' "${ENV_FILE}")"

echo "[4/4] Checking /ready and running zero-PII post_deploy_smoke.py on http://127.0.0.1:${APP_PORT}..."
for i in $(seq 1 15); do
  if python3 -I -B -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${APP_PORT}/ready', timeout=2)" >/dev/null 2>&1; then
    python3 -I -B "${REPO_ROOT}/autoca/deploy/post_deploy_smoke.py" "http://127.0.0.1:${APP_PORT}"
    echo "OK: ReduceTaxPe container is healthy, smoke-tested & ready on 127.0.0.1:${APP_PORT} (keep behind Nginx TLS)."
    exit 0
  fi
  sleep 2
done
echo "ERROR: /ready probe did not pass within 30s." >&2
exit 1
