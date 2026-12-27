# PRIVACY_DPDP (WIP chunk 3 of Milestone M1)

Owner DEV-07, peer checker DEV-08. Status DRAFT_UNAPPROVED, version 0.0.3. This is a work-in-progress chunk, not a milestone delivery.

## What is here
- SPEC.md - purposes, inventory table, planned items, data-flow map, retention skeleton (read this first)
- OPEN_QUESTIONS.md - numbered questions with two readings each
- data_inventory.json, retention_schedule.json, sources.json, pack.json - machine-readable files
- reference_model.py, test_pack.py - consistency model and tests for the files above
- MANIFEST.sha256 - hash of every file in this folder except itself
- Outside this folder, in contrib/DEV-07/: the generator, the annex CODE_OBSERVATIONS_5_5_0.md, and the maps DPDP_ACT_CLAUSE_MAP.md, DPDP_RULES_CLAUSE_MAP.md and CERTIN_DIRECTIONS_MAP.md

## How to run the tests
From this folder: `python3 -m unittest -v` (Python 3.10+, standard library only).

## What is missing for M1
Lawful-basis table, notices EN and HI, request SOP, breach runbook, DPIA, vendor questionnaire, scenarios.json, check_mutations.py and mutation_results.json. Mutation check is NOT_RUN.

## Honesty notes
Clauses are cited only from texts read in full: the Act (India Code copy) and, in third-party copies, the Rules and the CERT-In directions; reading levels are in sources.json, and whether a clause applies to TaxDesk is NEEDS_VERIFICATION. Every retention class is UNDECIDED. Synthetic data only.
