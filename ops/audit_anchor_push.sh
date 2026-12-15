#!/usr/bin/env sh
# Status: UNTESTED_ON_TARGET
# Off-box audit hash-chain anchor collector (pairs with GET /api/v1/audit-events/verify?anchor=...).
set -eu

ANCHOR_LOG="${ANCHOR_LOG:-/var/backups/taxdesk/audit_anchors.jsonl}"
TS_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "UNTESTED_ON_TARGET (${TS_UTC}): query tenant audit_head via MySQL read-only role and append off-box to ${ANCHOR_LOG}"
