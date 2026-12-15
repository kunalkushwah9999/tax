# Team Governance Docs & ADR-014 Report (`TEAM_DOCS_M1`) - DEV-10

## 1. Verdict Claimed

`DRAFT_UNAPPROVED, ready for lead review` (governance documentation patch + Stage A stack ADR; zero tax approval or user-capacity claims).

## 2. What Was Built

- `team/DOC_HYGIENE.patch` - Unified diff (`patch -p0`) updating `README.md`, `HANDOFF.md`, `team/README.md`, and `INTEGRATION_LOG.md` to remove external Drive and `"nine developers"` references and document the active 11-developer (`DEV-01..DEV-10` zips + `DEV-11` `neon/work`) gate and Team Lead review process. Protected root files and existing `team/README.md` remain unmodified on disk until merged.
- `team/ADR-014_stack-decision.md` - Stage A architecture decision adopting Python stdlib + SQLite WAL + vanilla web (`web/`), deferring Java 17 + MySQL 8 to Stage B, with explicit consequences, risks (single process, SQLite WAL write-lock serialization, no horizontal multi-node scale), concrete measurement revisit triggers, and `Owner: Founder (Kunal Kushwah)`.
- `team/verify_team_docs.py` - Pure stdlib `-p0` unified diff applier/validator, `ADR-014` structure verifier, and GNU `patch --dry-run -p0` wrapper.
- `team/test_team_docs.py` - `8` stdlib tests validating `ADR-014`, real GNU `patch --dry-run -p0` application across all 4 target docs, in-memory patch parser edge rejections, zero leftover stale terms, zero CR bytes, and pure ASCII everywhere except documented UTF-8 removal context inside `DOC_HYGIENE.patch`.
- `team/check_mutations.py` - `22` mutants planted in a temporary isolated copy (`22/22` killed).
- `team/make_manifest.py` & `team/MANIFEST.sha256` - Both-ways sorted SHA-256 manifest covering the `10` added `Z3` files under `team/`.
- `team/{SPEC,DESIGN,DECISIONS,GAPS}.md` - Specification, 10 failure modes, decisions (`DEC-TM-01..04`), and honest gaps (`G-TM-01..03`).
- `contrib/DEV-10/TEAM_DOCS_M1_REPORT.md` & `contrib/DEV-10/TEAM_DOCS_M1_HANDOFF.md` - Final report and 1-page handoff.

## 3. Final Numbers

- `unittest discover -s team`: `8` tests run, `8` passed (`0.034s`).
- `patch --dry-run -p0 -i team\DOC_HYGIENE.patch`: exit `0`, cleanly checks all 4 target files (`README.md`, `HANDOFF.md`, `team/README.md`, `INTEGRATION_LOG.md`).
- `team/check_mutations.py`: `mutants planted: 22, killed: 22`.
- `team/make_manifest.py --check`: `manifest OK: 10 file(s)`.
- Residual stale scan on patched copies of all 4 files: zero `"AI-DEVELOPMENT-TEAM"`, zero `"nine AI developers"`, zero `"on/to/through Drive"`, zero `"shared Google Drive"`.

## 4. Exact Commands Run & Outputs

```cmd
patch --dry-run -p0 -i team\DOC_HYGIENE.patch
checking file README.md
checking file HANDOFF.md
checking file team/README.md
checking file INTEGRATION_LOG.md

python -I -B team\make_manifest.py --check
manifest OK: 10 file(s)

python -I -B -m unittest discover -s team -p "test*.py"
Ran 8 tests in 0.034s
OK

python -I -B team\check_mutations.py
mutants planted: 22, killed: 22
```

## 5. Verification Vector / Case Table

| Test ID | What It Checks | Reference |
|---|---|---|
| `test_01`..`test_03` | `ADR-014` required Owner (`Founder`), deferred Java/MySQL, risks, measurable triggers, negative guards against overclaims/CR | `ADR-014_stack-decision.md` |
| `test_04`..`test_05` | `DOC_HYGIENE.patch` LF-only, targets all 4 docs, passes `patch --dry-run -p0`, and cleanly applies in standalone/repo modes | `SPEC.md` |
| `test_06`..`test_07` | Rejects CR in patches, context mismatch, deletion mismatch, path mismatch, bad hunks, missing targets, leftover Drive/nine-dev strings | `DESIGN.md` #1..#8 |
| `test_08` | Verifies zero CR bytes across all Z3 files and strict 7-bit ASCII across all files except documented UTF-8 patch context | `DEC-TM-02` |

## 6. Parameter Table

No legal or statutory parameters exist in `team/` (`Z3` covers governance documentation and Stage A stack architecture only; `ADR-014` revisit thresholds (`0.5% SQLITE_BUSY`, `100 ms` write wait p95, `300 ms` VM compute p95 over `>= 5` min) are operational decision triggers).

## 7. Gap List (`GAPS.md`)

- `G-TM-01` (**M**): Target docs stay unpatched until founder/Team Lead executes `patch -p0 -i team/DOC_HYGIENE.patch`.
- `G-TM-02` (**M**): `ADR-014` trigger numbers await empirical VM tuning once Oracle Always Free benchmarks run.
- `G-TM-03` (**L**): Patch targets exact `8dc64dd` / `220c374` context lines and needs rebase if root docs change before `Z3` merge.

## 8. Open Legal Questions for a CA

None introduced by `Z3` (`team/` governance docs contain zero tax calculations; existing `0/30` golden and `0/12` ITR approval status remains unchanged and honestly stated).

## 9. What I Did NOT Do

- Did NOT edit `README.md`, `HANDOFF.md`, `INTEGRATION_LOG.md`, or `team/README.md` directly.
- Did NOT commit or copy pre-existing `team/README.md`, `ADR-011*`, or `ADR-012*` into `DEV-10_TEAM_DOCS_M1_r1.zip`.
- Did NOT claim any CA approval or production user scale capacity.

## 10. Section 10 Fresh-Directory Self-Check

Verified on reproducible `DEV-10_TEAM_DOCS_M1_r1.zip` unpacked into an isolated empty `fresh/` directory:
- Namespace check: ONLY newly created `team/**` files (`11` files including `MANIFEST.sha256`) and `contrib/DEV-10/TEAM_DOCS_M1_{REPORT,HANDOFF}.md` (`13` entries total; zero root files, zero pre-existing baseline overwrites, zero nested zips).
- UTF-8 / Byte hygiene: Zero CR bytes; pure 7-bit ASCII on `12/13` files; documented UTF-8 (`DEC-TM-02`) on `team/DOC_HYGIENE.patch` `-` deletion context matching existing repository files.
- Executed inside `fresh/`: `unittest discover -s team`, `make_manifest.py --check`, and `check_mutations.py` (`22/22` killed) pass cleanly.
