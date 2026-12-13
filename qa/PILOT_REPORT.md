# Pilot of `qa/verify_delivery.py` 1.0.0

Date 2026-12-12. Python 3.12.3, Ubuntu 24.04, 1 CPU. Repo = `kunalkushwah9999/tax` HEAD 012dad8. Everything below was run, not estimated. Status DRAFT_UNAPPROVED: a verdict is an engineering gate, not a CA approval.

## 1. ICI_0_1 (the frozen contract)
Repo mode, `python3 -I -B qa/verify_delivery.py <repo> --include-sealed`:
- No S1, S2 or S3 finding in `rulepacks/_contracts/ICI_0_1/`. One S3 heuristic hit (`1900 <= start <= 2200` in `reference_model.py`, a year plausibility range, not a legal number) is **waived by a waiver that DEV-09 only PROPOSED** (`qa/waivers.json`; the Team Lead has not confirmed it). Without that waiver the pack gets ACCEPT_WITH_FIXES.
- 51 tests OK, 28/28 mutants killed, recounted on a clean copy; equal to the delivered `mutation_results.json`. Manifest checked both ways: clean.
- S4 notes only: Drive path text in `sources.json` (`drive:...`, no link), a float in an intentionally invalid example, floats in test code.

## 2. Whole repo, as CI will run it (`--static-only`, sealed `taxdesk/` not scanned)
VERDICT **REJECT** (exit 2): S1 = 2, S3 = 6 (the six committed zips), 1 waived.
- Seal: `HEAD:taxdesk` = d7a3622ea42384dbde87fe7bd3b3ccfd03f7ede8 (matches), working tree clean.
- The two S1 are `DRIVE_LINK` (a Drive file URL) inside the committed DEV-05 zip, in `sources.json` line 198 and `build_rules.py` line 244. The URL itself is not copied into any report.
- With `--include-sealed` the sealed 5.5.0 tree was scanned once as well: one S1 `PII_EMAIL` (`WorkspaceTests.java`, address on `tax.example.in`; `.in` is a real country domain, only example.com/.net/.org are reserved), eight S3 `SECRET_ASSIGNMENT` guesses (test passwords in Java and JS), 17 S3 binaries (jars and similar) and 32 S4 images. Sealed files cannot change, so CI skips them; the finding stays in this report only.

## 3. The six zips in `incoming-zips/` (zip mode, base = repo, tests and mutations run)
| Zip | Verdict | S1 / S2 / S3 | Tests | Mutants (rerun) | Main findings |
|---|---|---|---|---|---|
| DEV-01 HPOS M1 r1 | ACCEPT_WITH_FIXES | 0 / 14 / 2 | 95 OK | 42/42 | reading level word x12, no report/handoff in `contrib/`, legacy root files |
| same, `(1)` copy | ACCEPT_WITH_FIXES | 0 / 14 / 3 | 95 OK | 42/42 | identical bytes; also a bad zip name |
| DEV-04 LIABILITY M1 r1 | ACCEPT_WITH_FIXES | 0 / 10 / 2 | 34 OK | 63/63 | reading level word x8, no report/handoff, legacy files; 3 findings waived (proposed) |
| DEV-05 DOCCHK M1 r1 | **REJECT** | 2 / 9 / 2 | 94 OK | 41/41 | **Drive link x2**, reading level x7, no report/handoff |
| DEV-07 WIP v002 | ACCEPT_WITH_FIXES | 0 / 3 / 3 | 42 OK | none | no mutation check, no report/handoff, bad name |
| DEV-07 WIP v003 | ACCEPT_WITH_FIXES | 0 / 3 / 3 | 43 OK | none | same |
The work behind the numbers is good: every pack passed its own tests and every delivered mutation count was reproduced exactly. What fails is hand-over format and one leak. Paste-ready notes: `qa/defects/2026-12-12_FOR_*.md`.

## 4. What the pilot changed in the tool (honest list)
The tool was tuned on these six zips, so it may be tuned too well to them. Changes made after the first pilot run:
1. Years like `1900..2200` in a range check stay flagged (legal dates look the same) but can now be waived per line; JSON money findings carry their key and value so a waiver can name them.
2. `FORBIDDEN_WORDS`-style names count as negation (DEV-07 lists banned words on purpose).
3. `REPLACE_...` values are placeholders, not secrets. Images and fonts are a note (S4), other binaries S3.
4. Mutation scripts are called the way each one wants (`--out FILE`, bare `FILE`, or nothing). DOCCHK's `--out` style was first reported as "unparsed".
5. File names containing `hostile`, `invalid`, `negative` or `malformed` mark deliberately bad input (S4 instead of a finding).
6. Dog-food: the first self-check of DEV-09's own zip found 2 false S1 (`caapproved` in a key set) and 2 S3; fixed, with tests.

## 5. Not done / not proven
- Windows was not run (code paths for `taskkill` and no `resource` limits exist, untested).
- Delivered code runs on the same machine with network and disk access. Unknown zips belong in CI or a throw-away VM.
- Waivers are only PROPOSED. Nothing was approved by the Team Lead.
- PAN, Aadhaar and phone checks are patterns plus one check digit; a real person's data in free text, a name or an address is not detected.

## 6. Timing
ICI zip 7.8 s; HPOS 6.2 s; LIABILITY 13 s; DOCCHK 11 s; repo static 10 s (all on 1 CPU, including test and mutation runs).
