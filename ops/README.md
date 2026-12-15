# TaxDesk Operations Runbook & Templates (`ops/`)

**Status: UNTESTED_ON_TARGET (DRY_TEMPLATES_ONLY, DRAFT_UNAPPROVED).**

All files under `ops/` are offline deployment templates derived from `app/docs/OPS_CONTRACT.md` and `app/config/params.json`. No Oracle Cloud VM, systemd host, Nginx reverse proxy, or MySQL 8 instance was provisioned or tested in this sandbox. Target metrics (`100,000` users, `30` concurrent, `p95 <= 300 ms`) remain unmeasured targets until benchmarked on named hardware with dated telemetry.
