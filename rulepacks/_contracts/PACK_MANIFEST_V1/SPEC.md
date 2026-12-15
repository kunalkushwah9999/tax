# PACK_MANIFEST_V1 Contract Specification

- **Contract ID:** `PACK_MANIFEST_V1`
- **Version:** `0.1.0`
- **Status:** `DRAFT_UNAPPROVED`
- **Period Covered:** `FY2025-26` (AY `2026-27`), resident `INDIVIDUAL`
- **Claims Status:** All 8 claim flags strictly `false`.

## 1. Purpose

`PACK_MANIFEST_V1` defines the pinned startup and per-run rule-pack manifest registry required by `app/docs/ADR-013_engine-hosting.md` and `app/api/openapi.json` (`ComputeRun.pack_manifest`), enforcing `ADR-012` pipeline order and SHA-256 integrity across contracts and rule packs.

## 2. Hard Invariants (`PM-01` .. `PM-12`)

1. **`PM-01` Claims & Status Lock:** `status` MUST be `"DRAFT_UNAPPROVED"`; every boolean inside top-level `claims` and per-entry `claims` MUST be strictly `false`.
2. **`PM-02` Closed Schema:** Only documented keys are permitted on top-level manifest, contract entries, and pipeline entries.
3. **`PM-03` ADR-012 Pipeline Order:** `pipeline[]` stage ranks MUST be monotonically non-decreasing (`HEAD` < `SETOFF` < `DEDVIA` < `LIABILITY`), with contiguous `order_index == 0..N-1`. At most one `SETOFF`, one `DEDVIA`, and one `LIABILITY` entry may appear per manifest. If `LIABILITY` is present alongside `DEDVIA` or `SETOFF`, `SETOFF` MUST precede `DEDVIA` MUST precede `LIABILITY`.
4. **`PM-04` Unique Identifiers:** No duplicate `pack_id` values inside `contracts`, inside `pipeline`, or across `contracts` and `pipeline`.
5. **`PM-05` Path Traversal Safety:** Every `relative_dir` MUST match `^rulepacks/[A-Za-z0-9_/-]+\Z` without `..`, backslashes, whitespace, or empty segments. Every `entrypoint_module` MUST match `^[A-Za-z0-9_]+\.py\Z`.
6. **`PM-06` Period Consistency:** Every pipeline entry `period` MUST match top-level `period` (`"FY2025-26"`).
7. **`PM-07` Integrity Digest (`bundle_sha256`):** Top-level `bundle_sha256` MUST equal the deterministic SHA-256 of canonical UTF-8 JSON `{period, assessment_year, contracts, pipeline}`.
8. **`PM-08` Entrypoint Function Lock:** `entrypoint_fn` MUST be `"run"` or `"compute"`, and `contract_version` MUST be `"0.1"` or `"0.1.1"`.
9. **`PM-09` Live Disk Binding (`verify_repo_bindings`):** Verifies each entry directory exists cleanly under `repo_root` without symlinks, internal `MANIFEST.sha256` matches every non-manifest file byte-for-byte with zero extra/missing files, `sha256(MANIFEST.sha256) == manifest_sha256`, `sha256(entrypoint_module) == entrypoint_sha256`, and `pack.json` matches pinned `pack_id`, `version`/`pack_version`, `status`, and all-false claim flags.
10. **`PM-10` Strict JSON Ingestion:** Rejects BOM, invalid UTF-8, trailing bytes, duplicate keys, floats, `NaN`/`Infinity`, nesting > `max_json_depth`, and oversize bodies > `max_json_bytes`.
11. **`PM-11` Downstream Projections:** `to_openapi_pack_manifest()` projects `pipeline` to closed `app/api/openapi.json` `PackRef[]` (`pack_id`, `pack_version`); `to_compute_result_manifest()` projects to `COMPUTE_RESULT_V1.pack_manifest` (`pack_id`, `pack_version`, `manifest_sha256`).
12. **`PM-12` Bounded Counts:** Respects schema `x-parameters` bounds (`min_entries`, `max_entries`).
