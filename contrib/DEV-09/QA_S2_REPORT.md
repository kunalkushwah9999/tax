# DEV-09 QA S2 report - `qa/verify_delivery.py`

Status DRAFT_UNAPPROVED. All claim flags false. A verdict from this tool is an engineering gate, not a CA approval.

## Built
`qa/verify_delivery.py` + `vd_core.py`, `vd_archive.py`, `vd_scan.py`, `vd_checks.py`, `vd_run.py` (standard library, Python 3.10+). Input: a zip (safe unzip: zip-slip, absolute and Windows-special names, symlinks, devices, encrypted entries, duplicate names without case, nested archives by name and magic bytes, `.pyc`/`__pycache__`/`.git`, 5,000 files / 100 MB streamed) or a repo folder. Checks: namespace list (`qa/namespaces.json`), `MANIFEST.sha256` both ways (hash, size, missing, unlisted, both line formats), sealed `taxdesk/` tree id (git or computed without git), claim flags and status words, banned wording and unmeasured scale claims, float money and legal-looking numbers (Python AST), reading levels, third-party imports, duplicate JSON keys / NaN, secrets, PAN, Aadhaar (Verhoeff), e-mail, phone, Drive links, delivered tests rerun from a clean copy (scrubbed environment, timeout, process-tree kill), mutation counts recomputed and compared with the delivered file. Output: machine JSON, `VERDICT: ...`, 5 Hinglish lines, `--notes` paste-ready defect notes. Waivers come only from `qa/waivers.json` next to the tool.
Also: `qa/check_mutations.py`, `qa/tests/` (vectors, fixtures, hostile, properties, units), `qa/PILOT_REPORT.md`, `qa/defects/` (notes for DEV-01, 04, 05, 07 and the Team Lead).

## Real results (Python 3.12.3, Ubuntu 24.04, 1 CPU)
- Tests: **170 run, 0 failures** (`python3 -I -B -m unittest discover -s qa/tests -p 'test*.py'`, 19 s): 60 zip vectors and 8 repo vectors written before the code, 21+ hostile-input tests, 11 property tests (seeded, 25 random trees each for manifests, verdict monotonicity, order independence, Verhoeff, tree hash equal to `git write-tree`), unit tests.
- Mutation check of the gate itself (`qa/check_mutations.py`): **97 planted, 97 killed, 0 survivors, 0 invalid** (63 s). A first run had 1 survivor (M97, "any text starting with MZ counts as a Windows program"); it was a real test gap and was closed with two new test cases.
- Pilot: ICI_0_1 has no S1/S2/S3 finding (one S3 heuristic hit waived by a PROPOSED waiver); six real zips checked, tests and mutation counts of every delivered pack reproduced exactly; DEV-05 zip is REJECT (Drive link in two files). Details: `qa/PILOT_REPORT.md`.
- Dog-food: the gate was run on this zip (see the chat reply for the verdict line).

## Gaps and assumptions
`qa/GAPS.md` (13 items; top two: delivered code runs on the same machine, Windows not run). Decisions D-01..D-14 in `qa/DECISIONS.md`. Assumptions: namespaces from the Sprint 1 table in `team/README.md` (VDA, ESOP, `app/` guessed); the repo is public; verdict words follow the brief, not the Team Lead's old words.
