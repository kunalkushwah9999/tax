# Container Build Report (`docs/deployment/CONTAINER_BUILD_REPORT.md`)

**Status:** **`PASS` in GitHub Actions CI (`51609928870`, job `container-build-smoke`)**; local machine lacks `docker`/`podman`.

## 1. Verified CI Build & Non-Root Runtime Smoke
- **CI Run:** `51609928870` (`feat/blocker-closure-b1-b7`, commit `76058d07`, job `container-build-smoke`, **`SUCCESS`**).
- **Root-cause fix verified in CI (`phase34`):** Initial build failed `/ready` because `gcc:14-bookworm` linked dynamically against GCC 14 `libstdc++` absent in `python:3.12-slim-bookworm`. Linking with `-static-libstdc++ -static-libgcc` (verified via `ldd`: `libc.so.6` only) and copying `integration/` + `rulepacks/` resolved startup cleanly.
- **Checks passed:** multi-stage `docker build -f autoca/deploy/Dockerfile -t autoca:ci .`, non-root user (`id -u` != `0`), `/ready` poll, `/health` HTTP `200`, and `/ready` HTTP `200`.

## 2. Remaining Release Hardening Before OCI Deploy
- Pin SHA-256 base-image digests for `gcc:14-bookworm` and `python:3.12-slim-bookworm` during production OCI image promotion.
- Configure container registry push + vulnerability scan (e.g., Trivy) and live OCI TLS reverse-proxy (`nginx.conf.example`).
