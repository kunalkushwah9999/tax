# Container Build Report (`docs/deployment/CONTAINER_BUILD_REPORT.md`)

**Status:** `NOT_RUN` locally (`docker` and `podman` absent on host); reproducible CI build job prepared and YAML-validated.

## 1. Packaging & Security Review
- **Dockerfile:** `autoca/deploy/Dockerfile` (multi-stage `gcc:14-bookworm` builder -> `python:3.12-slim-bookworm` runtime).
  - Non-root user: `autoca` (`--shell /usr/sbin/nologin`).
  - Zero secrets baked into image layers (`.env` excluded by `.dockerignore`).
  - Graceful shutdown: **`STOPSIGNAL SIGTERM`** added in Phase 32.
  - Built-in `HEALTHCHECK` probing `http://127.0.0.1:8795/ready`.
  - Release hardening note: pin base-image SHA-256 digests during authorized OCI release build.
- **Compose:** `autoca/deploy/docker-compose.yml` (`read_only: true`, `tmpfs: /tmp`, `no-new-privileges:true`, persistent volume `autoca_data:/data`, `restart: unless-stopped`).
- **Local binary check:** `which docker podman` returned empty — privileged container daemon was NOT installed.

## 2. CI Build Job Prepared (`.github/workflows/ci.yml`)
- Job: `container-build-smoke` (`docker build -f autoca/deploy/Dockerfile -t autoca:ci .`, verifies `id -u` is non-zero, runs container with `--network host`, polls `/ready`, verifies `/health` & `/ready`, removes container cleanly via `trap`).
- **Execution status:** **`NOT_RUN`** until authorized push triggers GitHub Actions runner.
