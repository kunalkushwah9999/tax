# TaxDesk test plan (owner DEV-09)

Status: DRAFT_UNAPPROVED. Applies to rule packs, the future app (`app/`) and tooling. The sealed `taxdesk/` 5.5.0 is read-only and is checked by its tree hash only.

## Rules that apply to every level
- Evidence is a command that was run, with its real output. "Should pass" is not evidence.
- Synthetic data only. Money is a two-decimal string and `Decimal`. No legal constant in code.
- Expected values are derived by hand (or from a cited official text), never by running the code under test.
- Python runs as `python3 -I -B -m unittest discover -s <folder> -p 'test*.py'` (`python3 -I test_pack.py` fails for ICI_0_1 because `-I` removes the folder from `sys.path`; discovery adds it back).

## Levels

| Level | Owner | Tools | Evidence path |
|---|---|---|---|
| L1 unit / vectors | pack developer | `unittest` | `rulepacks/<PACK>/vectors.json`, `test_pack.py` |
| L2 mutation | pack developer; DEV-09 recounts | `check_mutations.py`, `qa/verify_delivery.py` | `rulepacks/<PACK>/mutation_results.json` |
| L3 property | pack developer | seeded `random.Random` | tests in `test_pack.py` (seed written in the file) |
| L4 hostile input / fuzz | pack developer | `unittest` | tests in `test_pack.py` |
| L5 contract (ICI) | consumer pack; contract owner DEV-04 | ICI `reference_model.validate` | conformance tests per consumer pack |
| L6 pipeline integration | DEV-09 (harness), pack owners | harness (not built yet) | `qa/pipeline/` (planned) |
| L7 REST / API | DEV-06 | `http.client`, JDK `java.net.http` | `app/` tests |
| L8 security | DEV-07 (tests), DEV-09 (CI) | CodeQL, secret scan, abuse tests | CI runs, `qa/verify_delivery.py` JSON |
| L9 performance / capacity | DEV-09 (kit), founder (runs on VM) | `qa/perf/` | `qa/perf/results/*.json` |
| L10 independent CA review | a real independent CA | CA workbook | CA-signed sheet kept by the founder |

| Level | Entry criteria | Exit criteria |
|---|---|---|
| L1 | Rule has a source id and reading level | At least 12 hand-derived vectors per pack; just below / at / just above every threshold; zero, negative, huge, rounding; both regimes; every age category where relevant; all pass |
| L2 | L1 green | At least 25 planted defects; every survivor listed with a reason; recount by `verify_delivery` equals the delivered file; hashes in the result file equal the delivered files |
| L3 | L1 green | Never negative where required, monotone where the law is monotone, idempotent, order-independent where required; seed recorded |
| L4 | Input format written down | Wrong types, NaN / Infinity / `1e999`, duplicate keys, leading zeros, negative zero, missing and extra fields, 10 MB input: a clear error code, never a traceback |
| L5 | ICI 0.1.0 frozen | Every ICI document a pack emits validates with no ERROR finding; every invalid example is refused; negative head reaching LIABILITY gives `SCOPE_BLOCKED` / `SET_OFF_REQUIRED` (ADR-012) |
| L6 | The packs in the chain accepted | At least 12 hand-derived end-to-end cases through head packs -> SETOFF -> DEDVIA -> LIABILITY; result envelope intact at every step; brought-forward facts give `BROUGHT_FORWARD_UNSUPPORTED` in M1 |
| L7 | API spec exists | Every endpoint: happy path, validation errors, auth missing / expired / wrong tenant, idempotent writes |
| L8 | L7 running | No cross-tenant read or write (IDOR), injection probes refused, login rate limit, TLS config checked, no secrets or PII in repo, CodeQL high alerts triaged |
| L9 | L7 green; DB seeded with `qa/perf/seed_users.py` | Run on the Oracle VM with `representative: true`: 30 concurrent for 60 s, p95 compute at most 300 ms (TARGET, NOT_MEASURED today), error rate at most 0.1% (PRODUCT_POLICY) |
| L10 | Packs at M2 quality; blank case sheet prepared | Real CA fills the cases. Today: **0 of 30** golden cases, **0 of 12** ITR-form cases. Only the CA's own work changes these numbers |

## Defect severity model
| Severity | Meaning | Examples | Effect |
|---|---|---|---|
| S1 blocker | Unsafe to merge | wrong tax amount; failing test; unsafe zip; secret or PII; claim flag true; sealed baseline or foreign file changed; manifest mismatch | REJECT; fix before anything else |
| S2 major | Merge possible only with a named fix | float money; missing report; mutation survivors; non-stdlib import | fix before the next release gate |
| S3 minor | Quality or convention | naming; heuristic "legal number in code"; legacy envelope files | fix in the next revision |
| S4 note | Information | waived finding; Drive path text without a link | none |

Defect note format (paste-ready, one per defect):
`FOR DEV-0X: DEF-001 [S1] <file> - <title>. Reproduce: <command>. Expected: <...>. Actual: <...>. Fix: <...>.`

## Release gates
A gate is passed only when every line is true. Gate numbers are not the `M<k>` in a developer's zip name.

| Gate | Needs | Decides |
|---|---|---|
| M0 repo hygiene | CI green on `main`; sealed tree hash `d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8`; no S1 from `verify_delivery` on the repo; no committed zips; GitHub setup done (`qa/FOUNDER_SETUP.md`) | Team Lead |
| M1 packs | M0 + each pack: L1-L5 exit met; zip had no S1/S2; peer check and Lead review recorded | Team Lead |
| M2 pipeline | M1 + L6; any Java port matches the Python vectors 100% | Team Lead |
| M3 synthetic alpha | M2 + L7 + L8; claim flags still false; L10 count reported as it is | Founder |
| M4 production candidate | M3 + measured load results on the Oracle VM (`representative: true`, raw JSON committed) + official ITR forms / schema validation for the year + DPDP checklist done (DPDP Act 2023 and Rules; commencement dates NEEDS_VERIFICATION) + backup/restore drill + L10 results from a real CA | Founder |

Passing a gate never flips a claim flag by itself.
