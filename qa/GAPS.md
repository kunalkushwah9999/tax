# DEV-09 gaps (STEP 3)

Severity as in TEST_PLAN.md. "Fix" = what was done; "Next" = what is left.

| Id | Sev | Gap | Fix / next step |
|---|---|---|---|
| G-01 | S2 | L6 pipeline harness (head packs -> SETOFF -> DEDVIA -> LIABILITY) does not exist | Next: build once SETOFF and DEDVIA are accepted |
| G-02 | S2 | `verify_delivery` runs delivered code on the machine it runs on (network and disk reachable) | Done: scrubbed environment, timeout, process-tree kill, CPU/file limits (POSIX), warning line, `--no-exec`. Next: run unknown zips only in CI or a throw-away VM; no stdlib way to block network |
| G-03 | S2 | Windows path (`taskkill`, no `resource`) is written but was never run | Next: one run on the founder's PC; report result |
| G-04 | S3 | Heuristics (legal numbers, money keys, secrets, wording, scale claims) have false positives and false negatives; tuned on 6 zips | Done: reasons printed, waivers per line. Next: re-tune after the next 10 zips |
| G-05 | S3 | Personal data check is pattern based: names, addresses, free text and card numbers are not detected | Next: add a Luhn check for card numbers; names stay a manual review |
| G-06 | S3 | The size guard that counts streamed bytes cannot be reached with Python's zipfile (it enforces header sizes); only the header sum is tested | Mutant M14 disables both guards together; keep both as defence in depth |
| G-07 | S3 | Waivers (4) are PROPOSED, not approved | Next: Team Lead confirms or removes them |
| G-08 | S3 | Reading-level vocabulary question (OFFICIAL_SUMMARY_READ) is open | Next: lead decides; one line in `vd_scan.READING_LEVELS` |
| G-09 | S3 | Repo mode does not check file names (Windows-illegal names, case clashes) of committed files | Next: reuse `name_problems` on `git ls-files` |
| G-10 | S3 | No `--apply` that unpacks an accepted zip safely into the repo; the founder still unzips by hand | Next: add after the founder has used the gate for a week |
| G-11 | S3 | Releases gates M0-M4 are a document; nothing enforces them | Next: a gate checklist job when M1 packs are merged |
| G-12 | S4 | Verdict words differ from the Team Lead's (ACCEPT_WITH_CHANGES / REWORK / HOLD) | Mapping in `defects/FOR_TEAM_LEAD` L-6 |
| G-13 | S4 | Namespaces for VDA, ESOP packs and `app/` are guesses | Lead edits `namespaces.json` |
