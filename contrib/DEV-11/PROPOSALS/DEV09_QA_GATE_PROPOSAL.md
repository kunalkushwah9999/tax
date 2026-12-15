# Proposal for DEV-09: QA Gate & CI Updates (Protected-Path Proposal)

Because `qa/` and `.github/` are protected under `R18`, these changes are proposed here for Team Lead review rather than applied directly.

1. **`qa/namespaces.json`:**
   - Register `DEV-11` (`integration/`, `rulepacks/_contracts/{RETURN_INPUT_V1,COMPUTE_RESULT_V1,ICI_0_1_1,PACK_MANIFEST_V1,ENGINE_PROTOCOL_V1}`, `rulepacks/{HPOS_FY2526,LIABILITY_FY2526,SALEXEMP_FY2526,ASSEMBLER_FY2526}`, `docs/privacy/`, `ops/`, `web/`) cleanly alongside existing contributors.
   - Regenerate `qa/MANIFEST.sha256`.
2. **Gate Scanner Adjustments (`qa/vd_scan.py` & `qa/verify_delivery.py`):**
   - Allowlist the four official synthetic placeholder PANs (`AAAAA0000A`, `ZZZZZ9999Z`, `ABCDE1234F`, `ZZZZZ0000Z`).
   - Support both `N/K` and `mutants planted: N, killed: K` mutation summaries cleanly.
   - Support `GIT-RANGE` (`origin/main..<sha>`) verification mode for Neon branch PRs.
   - Honor `# not money` waivers for non-money float timings (`time.monotonic()` deltas, etc.).
3. **CI Workflow Suggestion (`.github/workflows/taxdesk-offline-ci.yml`):**
   - Execute `python3 -I -B integration/run_all_tests.py` + `python3 -I -B integration/scan_repo.py rulepacks/ASSEMBLER_FY2526 integration web ops docs/privacy` + check sealed `git rev-parse HEAD:taxdesk == d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`.
   - Honest caveat: CI checks contract conformance, determinism, and static hygiene; it does NOT constitute legal/CA verification of tax rules.
