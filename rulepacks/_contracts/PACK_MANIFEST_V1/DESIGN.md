# PACK_MANIFEST_V1 Design

## 1. Two-Layer Integrity Verification

1. **Offline Structural + Digest Check (`validate` / `validate_json`):** Verifies closed schemas, `ADR-012` pipeline stage monotonicity, unique `pack_id`s, safe relative paths, claim flags, and cryptographic `bundle_sha256` consistency over canonical JSON without touching disk.
2. **Physical Workspace Pin Check (`verify_repo_bindings(doc, repo_root)`):** Walks each pinned directory under `repo_root`, checks absence of symlinks, validates `MANIFEST.sha256` internally (`_iter_files` vs listed hashes), compares exact SHA-256 of `MANIFEST.sha256` and `entrypoint_module`, and cross-checks `pack.json` (`id`/`pack_id`, `version`/`pack_version`, `claims`).

## 2. Helper Projections

- `to_openapi_pack_manifest(doc)` -> `list[{"pack_id", "pack_version"}]` for `app/api/openapi.json` `ComputeRun.pack_manifest`.
- `to_compute_result_manifest(doc)` -> `list[{"pack_id", "pack_version", "manifest_sha256"}]` for `COMPUTE_RESULT_V1.pack_manifest`.
- `build_live_entry(...)` + `compute_bundle_sha256(...)` enable deterministic manifest construction during engine startup (`S3`).
