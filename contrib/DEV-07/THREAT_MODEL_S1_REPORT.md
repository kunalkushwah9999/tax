# REPORT - DEV-07 slice S1: threat model (revision r1)

Status: DRAFT_UNAPPROVED. No security review, penetration test or CA review exists. Every claim flag stays false: approved, security_reviewed, pentested, ca_reviewed, filing_ready, production_ready.

**Read this first:** the 5.5.0 source was NOT read in this session (no network in the sandbox; the only GitHub copy reachable was a stale 3.0.0 page; see D07-001). The "what exists and what is missing" part of the threat model is therefore built from the task text and the stale README, and every row says so. `verify_source_claims.py` is the one-command way to upgrade it (see the handoff).

## What was built

All paths are inside `docs/security/` and `contrib/DEV-07/`; nothing under `taxdesk/` was read, edited or copied.

| Item | What it is |
|---|---|
| `THREAT_MODEL.md` | STRIDE model of browser, Nginx TLS, Java API, MySQL, document store, payment webhooks, e-mail and SMS, admin and ops, CA staff roles, backups, secrets, supply chain and DNS. 16 elements, 15 assets, an ASCII data-flow diagram with 10 trust boundaries, a 35-row control inventory (EXISTS, PARTIAL, MISSING or UNKNOWN, each with an evidence tag), a 16-row STRIDE matrix, **20 ranked threats** with attack story, mitigations (each with cost and a test id), residual score, owner and priority, a watch list of 6, the 9 tax-specific abuse cases mapped to cards, and a catalogue of **82 tests** (all NOT_WRITTEN) tagged with assumed DEV-09 levels L1-L10 |
| `DESIGN.md` | STEP 1: who is hurt, how the portal, ClearTax, Tax2win, Quicko, TaxBuddy, myITreturn, Winman and CompuTax handle it (not re-researched, tagged), three options with advantages, disadvantages and fixes, the choice, out of scope, PROBLEM to FEATURE/RULE to TEST ID table |
| `GAPS.md` | STEP 3: 25 gaps from three viewpoints (hostile reviewer, CA, taxpayer on a cheap phone) plus process gaps, with severity and next step, and five questions for a lawyer, a CA and a security tester |
| `claims.json` + `tools/verify_source_claims.py` | 18 grep-level claims and a read-only reader that prints PATTERN_FOUND, NO_REVIEW_HITS, REVIEW_NEEDED, PATTERN_NOT_FOUND, FORBIDDEN_FOUND or FILE_NOT_FOUND with file, line and SHA-256. Never writes, never follows symlinks, no network, refuses ReDoS-shaped patterns |
| `tools/check_threat_model.py` | Structure checker with about 55 finding codes: counts, scores, bands, ranking order, owners, priorities, matrix consistency, test references, control inventory, abuse cases, summary drift, overclaiming words, capacity figures without a TARGET label, personal-data and secret patterns, input limits (2 MB, 20,000 lines, 20,000 characters per line) |
| `tools/make_manifest.py`, `MANIFEST.sha256` | sha256 and size of every file in the zip (except itself); `--verify` also fails on stray, missing or symlinked files |
| `tests/` | `run_all.py`, `test_checker.py`, `test_verifier.py`, `test_repo.py`, `docgen.py` (independent synthetic-document builder), `check_mutations.py` |

Top risks, in plain words: someone reads another taxpayer's or another CA firm's return (T01) or takes over a CA account (T02), both scored 20 and both P0; a solo founder weakens a control to deploy (T04, F-1 and F-2) or never notices a breach (T05); one free VM and one key with no tested restore (T07, T17).

## Test results

Command: `python3 -I docs/security/tests/run_all.py`. Python 3.12.3, x86_64 sandbox with one CPU core, about 14 seconds. These are tests of the **tools of this slice**; the 82 product tests in the catalogue are not written and are not counted.

| Module | Run | Passed | Failures | Errors | Skipped |
|---|---|---|---|---|---|
| test_checker.py | 244 | 244 | 0 | 0 | 0 |
| test_verifier.py | 71 | 71 | 0 | 0 | 0 |
| test_repo.py | 35 | 35 | 0 | 0 | 0 |
| **Total** | **350** | **350** | **0** | **0** | **0** |

What the 350 are (step 2 of the method, adapted to a document and its tools):

- (a) Hand-derived vectors, expected values written by hand or by `docgen.py`, never by the tool under test: 14 score and band pairs, 11 band edges (including 9/10, 14/15, 19/20 and out of range), 28 number-syntax cases (leading zero, negative zero, NaN, Infinity, 1e999, full-width and Arabic-Indic digits, non-text), 105 single-defect vectors on a synthetic 20-threat document, 13 negative vectors that must stay clean (CRLF, BOM, trailing spaces, reserved e-mail domain, documentation IP range, version numbers), and 8 exact boundaries (document 2,000,000 bytes, 20,000 lines, 20,000 characters, 60 cards, story 60, residual text 10, criterion 15).
- (c) Reference check: the real `THREAT_MODEL.md` is re-parsed independently in `test_checker.py` (scores, bands, order, owners, nine abuse cases, no approval claimed, every test NOT_WRITTEN, capacity figures labelled) and by the tool (0 findings with `claims.json`).
- (e) Seeded property tests (fixed seeds): 60 random valid documents of 9 to 30 threats give no findings; determinism over 20; row order of 8 tables shuffled over 25 documents; 390 single corruptions are all noticed; 21 negative numbers refused; adjacent unequal swaps always flagged over 25 documents; `--write-summary` restores and is idempotent over 8 documents; 40 planted score errors found.
- (f) Hostile input: empty, whitespace, 10 MB (clear TM-E-TOOBIG), NUL byte, invalid UTF-8, a 1 MB single line, 30,000 lines, wrong types (None, int, float, list, dict, bytes against text and the reverse), a 15,000-pipe row, a 15,000-character cell, a pathological mitigation line (finishes under 3 s), 400 random printable garbage documents, 150 truncations and 150 random line deletions of the baseline (never TM-INTERNAL, never silently passing); strict JSON for `claims.json` (duplicate keys, NaN, Infinity, 1e999, not JSON, wrong shape, invalid UTF-8, over-size); directory, missing and NUL-byte paths.
- (g) Security tests for the one interface this slice has (files): the verifier ignores symlinked files and folders (including a link that stays inside the tree), refuses a symlink on a direct read, rejects `..` and path separators in claim file names, rejects catastrophic-backtracking patterns, never modifies the tree (hashes and mtimes compared), caps files, bytes, evidence and line length; the manifest tool refuses `..`, absolute, drive-letter, backslash and duplicate paths and detects changed, missing, extra, pycache and symlinked files; a hygiene scan finds no PAN-like text, 12-digit numbers, e-mail addresses, public IPs, key blocks, secrets, OCI ids or Drive links in any file of the zip, and no absolute path or Google link either. There is no REST interface in this slice, so there are no REST tests.
- Repo rules checked as tests: stdlib-only imports, no network modules, no `eval`, only the two documented writers, every Python file compiles, only the two namespace folders, no product source file names, no symlinks or large files, the manifest matches, DESIGN.md within two pages with test ids that exist, GAPS.md table well formed, report and handoff sections present.

The tests also run one by one: `python3 -I docs/security/tests/test_checker.py` and `python3 -m unittest discover -s docs/security/tests` both work without adding anything to `sys.path`, because modules are loaded by explicit path.

## Mutation check

Command: `python3 -I docs/security/tests/check_mutations.py` (about 3 minutes on one core; `--docs` takes seconds).

| Part | Planted | Killed or caught | Survivors |
|---|---|---|---|
| A. Code mutants: `check_threat_model.py` | 81 | 80 | 1 (equivalent) |
| A. Code mutants: `verify_source_claims.py` | 28 | 27 | 1 (equivalent) |
| A. Code mutants: `make_manifest.py` | 14 | 12 | 2 (equivalent) |
| **A. Total code mutants** | **123** | **119** | **4, all declared equivalent, 0 invalid** |
| B. Defects planted in the real document and in `claims.json` | 46 | 46 | 0 |

Mutants include off-by-one band and range edges, wrong operator (sum for product), inverted comparisons, a 10x limit, dropped checks, loosened regexes, removed lint, wrong exit codes, a weaker hash, a symlink followed, an absolute path allowed. The four survivors, listed honestly:

- M072 (CRLF not normalised when generating the summary): every parsing step strips trailing whitespace, so a left-over CR changes nothing.
- M097 (symlinked folder kept in the walk): `os.walk(followlinks=False)` never enters it; the explicit skip is a second line of defence.
- M116 (absolute paths allowed in the manifest): a leading slash gives an empty first segment that the dot-segment check already rejects.
- M122 (a symlink in place of a listed file passes verify): `collect()` already reports every symlink.

What the mutation check taught while it was being built (all fixed before r1): verifier mutants were first "killed" for the wrong reason (the mutated copy had no `claims.json` next to it), 12 missing boundary or negative tests were added after survivors (control row with an unknown threat, last abuse case missing, latency and user-count figures without a label, empty table, title with a pipe, story and residual length edges, CRLF line length, an in-tree symlink, per-claim file cap for named files, path-order of results, extension case, direct symlink read, manifest path order), and one test that could not discriminate (a 201-claim list) was replaced by one that checks the error text.

What this check cannot catch: a wrong threat judgement, a wrong score that is well formed, or an EXISTS row that is false but correctly tagged. Only the source reader and a second human can.

## Clean-room rerun

The candidate zip (18 files) was unzipped into an empty folder and run there with `python3 -I`: `run_all.py` 350 run, 350 passed, 0 failures, 0 errors, 0 skipped; the checker 0 findings; `make_manifest.py --verify` OK; `check_mutations.py --docs` 46 of 46 caught; the lead's grep for Google links, Linux home paths and Windows user paths found nothing; no `__pycache__` folder, `.pyc` file or symlink; `verify_source_claims.py` without a `taxdesk/` folder exits 2 with a clear `VS-E-INPUT` message. The final zip differs from the candidate only in this report and the manifest; the same run was repeated on the final zip and is quoted in the chat reply. The code-mutant numbers above come from the staging tree and were not recomputed inside the final zip.

## Gaps

Full list with severity and next step: `docs/security/GAPS.md` (25 rows). The three that matter most:

1. **HIGH, G01:** the 5.5.0 source was not read; every EXISTS, PARTIAL and MISSING row rests on the task text or the stale README.
2. **HIGH, G02:** all 82 tests are NOT_WRITTEN; residual scores are a plan, not a status.
3. **HIGH, G15:** a firm, staff and client model may not exist in 5.5.0; T01 and T10 depend on it before any CA beta.

## Assumptions

- DEV-09's levels L1-L10 mean what section 0.3 says (D07-002); DEV-06 and DEV-08 own what D07-003 says.
- Likelihood and impact are one author's judgement over 12 months after real data is stored (D07-004).
- The 3.0.0 README is a fair guide to 5.5.0 for rows tagged STALE_README_3_0_0; it may be out of date.
- The manifest format is a guess (D07-008). OWASP and NIST references are from memory (MEMORY_ONLY). The CERT-In and DPDP clocks are SECONDARY_SOURCE; the Oracle idle-reclaim rule is PROMPT_FACT and is checked in slice S3.
- ADR-011 (law silent or ambiguous) was not needed: this slice contains no tax-law reading. ADR-011 and ADR-012 themselves were not read.

## Decisions

Full text in `contrib/DEV-07/DECISIONS.md`: D07-001 source unreadable, continue with evidence tags; D07-002 assumed levels; D07-003 assumed owners; D07-004 scoring and horizon; D07-005 attacks only, compliance in S2; D07-006 merges to keep the nine abuse cases in the top 20; D07-007 current and residual; D07-008 manifest format; D07-009 read-only pattern verifier; D07-010 no test status without a run; D07-011 structure not truth; D07-012 two evidence vocabularies; D07-013 names; D07-014 two of five searches used; D07-015 no workflow added.
