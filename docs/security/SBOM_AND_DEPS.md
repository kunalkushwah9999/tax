# Dependency Policy & SBOM (`docs/security/SBOM_AND_DEPS.md`, `WP E07`)

- Policy file: [`integration/dependency_policy.json`](../../integration/dependency_policy.json) (`0` approved third-party packages in core roots `rulepacks/`, `integration/engine/`, `integration/assurance/`).
- Lock/import checker: `python3 -I -B integration/dependency_tools/check_deps.py`
- CycloneDX 1.5 SBOM: [`docs/security/SBOM.cdx.json`](SBOM.cdx.json) generated/checked via `python3 -I -B integration/dependency_tools/make_sbom.py --check`.
- Offline install per component (Linux & Windows):
  - Core engine, platform, AutoCA backend: **zero pip packages required** (Python 3.10+ stdlib only; `python -I -B tools/run_dev.py`).
  - AutoCA C++20 engine: local `g++` (`make -C autoca/cpp_engine`).
  - Web tests: local `node` (`node --test web/tests/*.test.mjs`, zero npm dependencies).
- CI vulnerability audit (`pip-audit` / `npm audit` / `cargo audit` / `govulncheck`): **`NOT_RUN`** (offline sandbox, zero third-party packages in active runtime).
