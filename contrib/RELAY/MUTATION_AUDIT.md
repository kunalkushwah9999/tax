# Mutation-Checker Vacuity Audit (`contrib/RELAY/MUTATION_AUDIT.md`, `WP A01`)

Date: `2026-12-27` | Branch: `relay/integrate-r12` | Runner: `integration/run_all_mutations.py --jobs 4 --timeout 300`

Summary: **`46/46` scripts `PASS`**, `planted=1594`, `killed=1585`, `doc_eq=9`, `survivors=0`.

## Per-Script Audit Table

| Script | Baseline | Planted | Killed | Doc Eq | Survivors | Seconds | Action |
|---|---|---:|---:|---:|---:|---:|---|
| `autoca/tests/check_egress_mutations.py` | `PASS` | 6 | 6 | 0 | 0 | 18.8 | New in WP C17 (NOOP + named kills) |
| `autoca/tests/check_mutations_autoca.py` | `PASS` | 24 | 24 | 0 | 0 | 109.4 | Fixed missing web symlink, parallelized 4x, added NOOP + H14 summary line (352s->109.4s) |
| `docs/ca_review/check_mutations.py` | `PASS` | 30 | 30 | 0 | 0 | 5.6 | Clean pass (0 survivors) |
| `docs/security/tests/check_mutations.py` | `PASS` | 169 | 165 | 4 | 0 | 236.1 | Clean pass (0 survivors) |
| `integration/assurance/check_mutations.py` | `PASS` | 8 | 8 | 0 | 0 | 12.1 | New in WP A04/A05 (NOOP + named kills) |
| `integration/engine/check_coverage_matrix_mutations.py` | `PASS` | 22 | 22 | 0 | 0 | 2.2 | Clean pass (0 survivors) |
| `integration/engine/check_mutations.py` | `PASS` | 26 | 26 | 0 | 0 | 3.7 | Clean pass (0 survivors) |
| `integration/engine/check_pack_intake_mutations.py` | `PASS` | 24 | 24 | 0 | 0 | 25.3 | Clean pass (0 survivors) |
| `integration/platform/check_e2e_mutations.py` | `PASS` | 22 | 22 | 0 | 0 | 0.2 | Clean pass (0 survivors) |
| `integration/platform/check_mutations.py` | `PASS` | 32 | 32 | 0 | 0 | 2.7 | Clean pass (0 survivors) |
| `integration/platform/check_result_export_mutations.py` | `PASS` | 22 | 22 | 0 | 0 | 2.1 | Clean pass (0 survivors) |
| `integration/platform/check_sqlite_ops_mutations.py` | `PASS` | 22 | 22 | 0 | 0 | 1.8 | Clean pass (0 survivors) |
| `integration/platform/check_t7_mutations.py` | `PASS` | 20 | 20 | 0 | 0 | 4.3 | Clean pass (0 survivors) |
| `integration/tests/check_mutations.py` | `PASS` | 39 | 39 | 0 | 0 | 26.0 | Clean pass (0 survivors) |
| `integration/tests/check_prepush_mutations.py` | `PASS` | 23 | 23 | 0 | 0 | 1.2 | Fixed vacuous nonexistent_dir_xyz probe in WP A02 |
| `integration/tests/check_safety_net_mutations.py` | `PASS` | 9 | 9 | 0 | 0 | 4.8 | Fixed false-positive BASELINE_FAIL_RE substring match in run_all_mutations.py |
| `ops/loadtest/check_mutations.py` | `PASS` | 24 | 24 | 0 | 0 | 124.2 | Clean pass (0 survivors) |
| `qa/check_mutations.py` | `PASS` | 97 | 97 | 0 | 0 | 40.3 | Clean pass (0 survivors) |
| `rulepacks/ASSEMBLER_FY2526/check_mutations.py` | `PASS` | 42 | 41 | 1 | 0 | 3.2 | Clean pass (0 survivors) |
| `rulepacks/BFCL_FY2526/check_mutations.py` | `PASS` | 25 | 25 | 0 | 0 | 7.2 | Clean pass (0 survivors) |
| `rulepacks/CG_EXEMPT_FY2526/check_mutations.py` | `PASS` | 25 | 25 | 0 | 0 | 4.6 | Clean pass (0 survivors) |
| `rulepacks/CG_FY2526/check_mutations.py` | `PASS` | 25 | 25 | 0 | 0 | 15.2 | Clean pass (0 survivors) |
| `rulepacks/CG_PROPERTY_FY2526/check_mutations.py` | `PASS` | 25 | 25 | 0 | 0 | 5.7 | Clean pass (0 survivors) |
| `rulepacks/COMPLIANCE_FY2526/check_mutations.py` | `PASS` | 29 | 28 | 1 | 0 | 3.7 | Clean pass (0 survivors) |
| `rulepacks/DEDVIA_FY2526/check_mutations.py` | `PASS` | 115 | 115 | 0 | 0 | 14.9 | Clean pass (0 survivors) |
| `rulepacks/ESOP_RSU_FY2526/check_mutations.py` | `PASS` | 25 | 25 | 0 | 0 | 5.6 | Clean pass (0 survivors) |
| `rulepacks/HPOS_FY2526/check_mutations.py` | `PASS` | 47 | 47 | 0 | 0 | 12.2 | Clean pass (0 survivors) |
| `rulepacks/ITRFORM_SELECT_FY2526/check_mutations.py` | `PASS` | 30 | 30 | 0 | 0 | 2.2 | Clean pass (0 survivors) |
| `rulepacks/LIABILITY_FY2526/check_mutations.py` | `PASS` | 71 | 70 | 1 | 0 | 16.0 | Clean pass (0 survivors) |
| `rulepacks/LOTMATCH_FY2526/check_mutations.py` | `PASS` | 25 | 25 | 0 | 0 | 24.3 | Clean pass (0 survivors) |
| `rulepacks/PRES_FY2526/check_mutations.py` | `PASS` | 28 | 28 | 0 | 0 | 0.2 | Clean pass (0 survivors) |
| `rulepacks/SALEXEMP_FY2526/check_mutations.py` | `PASS` | 40 | 40 | 0 | 0 | 7.3 | Clean pass (0 survivors) |
| `rulepacks/SALPERQ_FY2526/check_mutations.py` | `PASS` | 25 | 25 | 0 | 0 | 3.5 | Clean pass (0 survivors) |
| `rulepacks/SETOFF_FY2526/check_mutations.py` | `PASS` | 58 | 58 | 0 | 0 | 23.4 | Clean pass (0 survivors) |
| `rulepacks/SURCHARGE_FY2526/check_mutations.py` | `PASS` | 26 | 24 | 2 | 0 | 30.0 | Clean pass (0 survivors) |
| `rulepacks/TRADER_FY2526/check_mutations.py` | `PASS` | 28 | 28 | 0 | 0 | 0.2 | Clean pass (0 survivors) |
| `rulepacks/VDA_FY2526/check_mutations.py` | `PASS` | 25 | 25 | 0 | 0 | 5.7 | Clean pass (0 survivors) |
| `rulepacks/WHATIF_FY2526/check_mutations.py` | `PASS` | 26 | 26 | 0 | 0 | 0.2 | Clean pass (0 survivors) |
| `rulepacks/_contracts/COMPUTE_RESULT_V1/check_mutations.py` | `PASS` | 32 | 32 | 0 | 0 | 9.6 | Clean pass (0 survivors) |
| `rulepacks/_contracts/ENGINE_PROTOCOL_V1/check_mutations.py` | `PASS` | 26 | 26 | 0 | 0 | 3.2 | Clean pass (0 survivors) |
| `rulepacks/_contracts/ICI_0_1/check_mutations.py` | `PASS` | 28 | 28 | 0 | 0 | 10.2 | Clean pass (0 survivors) |
| `rulepacks/_contracts/ICI_0_1_1/check_mutations.py` | `PASS` | 28 | 28 | 0 | 0 | 9.9 | Clean pass (0 survivors) |
| `rulepacks/_contracts/PACK_MANIFEST_V1/check_mutations.py` | `PASS` | 26 | 26 | 0 | 0 | 4.5 | Clean pass (0 survivors) |
| `rulepacks/_contracts/RETURN_INPUT_V1/check_mutations.py` | `PASS` | 29 | 29 | 0 | 0 | 10.2 | Clean pass (0 survivors) |
| `team/check_mutations.py` | `PASS` | 22 | 22 | 0 | 0 | 1.9 | Clean pass (0 survivors) |
| `web/tests/check_mutations.py` | `PASS` | 44 | 44 | 0 | 0 | 24.0 | Clean pass (0 survivors) |

Notes: `NOT_REPRESENTATIVE` local Linux x86_64 timings (12 CPUs, Python 3.14.11). No mutant was weakened or deleted; all `9` equivalents are documented inside their respective scripts.
