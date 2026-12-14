# DECISIONS - DEV-07 (security, privacy, devops)

Rule from the common rules: never ask the founder; decide, write the decision here, move on. Each entry says what was decided, why, and how to reverse it. Status of every decision: DRAFT_UNAPPROVED (nobody has reviewed them).

## D07-001 The 5.5.0 source could not be read; continue from the task FACTS with evidence tags

- Why: `git clone` failed (no network in the sandbox); the web fetch returned only a stale stored copy of the repo root page (dated 2026-11-04, product at 3.0.0, an older folder layout); tree pages are closed to bots, a blob page hit a rate limit, raw URLs are refused unless already seen.
- Decision: write the threat model anyway, tag every row with its evidence (PROMPT_FACT, STALE_README_3_0_0, SOURCE_READ_5_5_0, NOT_READ), allow only UNKNOWN for NOT_READ rows, set `source_verification: NOT_DONE`, and ship `verify_source_claims.py` so one command on the real repo upgrades the rows.
- Reverse: when verifier output is available, change tags in r2; the checker then allows SOURCE_READ_5_5_0 once the header says DONE.

## D07-002 DEV-09's levels L1-L10 are assumed

- Why: the task says "reference DEV-09's levels L1-L10" but does not define them and the file that might was not readable.
- Decision: an assumed map in section 0.3 of the threat model (L1 unit and vectors ... L10 drills and independent checks), marked ASSUMPTION. Every test also carries a `kind` that stays meaningful if the numbers change.
- Reverse: replace the ten rows between the LEVELS markers; the checker validates every test against that table.

## D07-003 Owners DEV-06 and DEV-08 are assigned by layer

- Why: the task names them as possible owners but does not describe their work.
- Decision: DEV-06 = server, API, accounts, storage; DEV-08 = UI, CA workbench, document intake; DEV-09 = tests, CI, GitHub workflows; FOUNDER = operations, accounts, process. Each card has one `owner` and optional `with` owners.
- Reverse: edit the `owner` and `with` fields; the checker only requires one of the four names.

## D07-004 Scoring scales, horizon and honesty about judgement

- Decision: likelihood and impact are 1 to 5 with written meanings; horizon is 12 months after real data is first stored; score = L x I; bands CRITICAL 20-25, HIGH 15-19, MEDIUM 10-14, LOW 1-9; ranking by score, then impact, then threat number; a threat with score 15 or more must be P0 or P1, 20 or more P0.
- Why: a fixed, checkable rule is better than an unexplained order. The numbers are judgement, not measurements, and the document says so.
- Reverse: change the tables and the thresholds in `check_threat_model.py` together (the tests will fail until both agree).

## D07-005 Scope of the scored list: attacks and operational failures only

- Decision: compliance gaps that are not attacks (retention schedule, erasure against backups, consent texts, nominee and children rules) are mapped in slice S2, not scored in S1. The backup-resurrection case stays in T07 because it is also an integrity failure.
- Reverse: add cards for compliance risks if the lead wants one register.

## D07-006 Merging threats so that the nine mandated abuse cases are all inside the top 20

- Why: ranking by score alone would have pushed refund tampering, webhook forgery and SQL injection out of the top 20.
- Decision: credential stuffing, optional 2FA, limiter bypass and TOTP abuse share T02; bearer links share T01; the single-VM outage, idle reclaim and flooding share T17; backup loss, exposure and resurrection share T07; refund tampering became "return data tampering" (T13). What fell out is on the watch list with a score.
- Reverse: split a card if one of its parts needs its own owner.

## D07-007 "Current" and "residual" scores

- Decision: the score is the exposure with only the evidenced controls; the residual score is what is expected if every listed mitigation is built and its test passes. All 82 tests are NOT_WRITTEN, so residual values are a plan, never a status. The checker forbids a residual above the current score.
- Reverse: none needed; re-score after tests exist.

## D07-008 Manifest format is a best guess

- Why: `rulepacks/_contracts/ICI_0_1/MANIFEST.sha256` was not readable.
- Decision: one line per file, `<sha256>  <size_in_bytes>  <path>`, sorted by path, `#` comment lines allowed, the manifest does not list itself, and `make_manifest.py --verify` also fails on unlisted files, symlinks and missing files.
- Reverse: the lead tells the expected format; `make_manifest.py` is a small change and the test pins the current format.

## D07-009 The source verifier is pattern matching, read-only and honest about it

- Decision: grep-level patterns in `claims.json`, verdicts PATTERN_FOUND, NO_REVIEW_HITS, REVIEW_NEEDED, PATTERN_NOT_FOUND, FORBIDDEN_FOUND, FILE_NOT_FOUND; it never writes, never follows symlinks, never uses the network, refuses patterns that look like catastrophic-backtracking shapes, and prints file SHA-256 values. A match means "read this line", a miss does not prove absence.
- Reverse: replace patterns with a person's line-level findings in r2.

## D07-010 No test may claim a status it has not earned

- Decision: while `test_status_policy` is ALL_NOT_WRITTEN the checker refuses PASSING, FAILING and WRITTEN_UNRUN in the catalogue. Only the tools of this slice have tests, and their results are in the report.
- Reverse: set the policy to MIXED in the header when real tests exist, and record each run in a report.

## D07-011 The checker verifies structure, not truth

- Decision: it checks counts, scores, ranking, owners, test ids, cross-table consistency, overclaiming words, capacity figures without a TARGET label and personal-data patterns. It cannot know whether a threat is real, a score is right or an EXISTS row is true; the documents say so in four places.

## D07-012 Two vocabularies for evidence

- Decision: system facts use PROMPT_FACT, STALE_README_3_0_0, SOURCE_READ_5_5_0, NOT_READ; legal and outside facts use the repo's reading levels (PRIMARY_TEXT_READ, EXCERPT, SECONDARY_SOURCE, MEMORY_ONLY, NEEDS_VERIFICATION). OWASP identifiers and the NIST reference are MEMORY_ONLY.

## D07-013 File and zip names

- Decision: zip `DEV-07_THREAT_MODEL_S1_r1.zip`; report and handoff `contrib/DEV-07/THREAT_MODEL_S1_REPORT.md` and `THREAT_MODEL_S1_HANDOFF.md` (pack = THREAT_MODEL, milestone = S1); DESIGN, GAPS, tools, tests and the manifest sit in `docs/security/`.

## D07-014 Searches used

- Two of the five allowed: (1) income-tax portal help on validating a bank account before a refund (used in T13, EXCERPT); (2) CERT-In directions of 28 April 2022 (6-hour report, 180-day logs; used in T05 and T16, SECONDARY_SOURCE). Nothing else was searched; competitor facts in DESIGN.md are MEMORY_ONLY or NEEDS_VERIFICATION.

## D07-015 No GitHub workflow was added

- Why: workflows belong to DEV-09. Suggestion for DEV-09: run `python3 -I docs/security/tests/run_all.py` in CI (no network, standard library only, about 20 seconds on one core).
