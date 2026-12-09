# HANDOFF — Team Lead (updated 2026-12-08)

## Who does what
- **Founder (Kunal):** pastes the developer prompts into nine Claude chats, says "Continue" in the Team Lead chat to trigger a review pass, pushes to GitHub, arranges the independent CA, supplies official inputs.
- **Team Lead:** architecture, standards, review, running tests/tools, merging into one master zip, telling the founder what to push. Writes **no project code**.
- **DEV-01 … DEV-09:** all code and specs, delivered as zips to Google Drive (`AI-DEVELOPMENT-TEAM/08-DEVELOPERS/DEV-0X/COMPLETED-TASKS`).

## State on 2026-12-08
1. **GitHub:** only `taxdesk_*` v1_8 needed to go to GitHub (it is cumulative: v1_3 to v1_7 contain nothing that v1_8 lacks). Until the founder pushes the update described in `GITHUB_PUSH_GUIDE.md`, origin/main is still the old flat 3.0.0 snapshot (commit `c596276`). The only old-root files that v1_8 lacks are the 11 `statutory_review` files; they are kept in `legacy/`.
2. **Drive (`AI-DEVELOPMENT-TEAM`)** holds the Team Lead's documents: `01-CONTROL-CENTER/{MASTER-PROMPT_v1, STANDARDS_v1, PROJECT-CONTEXT_v1, TEAM-RULES_v1, REVIEW-PROTOCOL_v1, the founder's paste sheet}`, `02-TEAM-COMMUNICATION/{ANN-001_KICKOFF, ANN-002}`, `03-TASK-MANAGEMENT/{TASK-BOARD_2026-12-06 (sheet), SPRINT-PLAN_Sprint1_v1}`, `06-TECHNICAL-DECISIONS/{ADR-LOG_v1, ADR-011}`, an `07-MASTER-SOURCE/OFFICIAL-INPUTS/` folder (still waiting for the founder's official documents), and in every `08-DEVELOPERS/DEV-0X/ASSIGNED-TASKS/`: `DEV-0X_PROMPT_FULL`, `DEV-0X_TASK-INSTRUCTIONS_S1_v1`, `DEV-0X_README_v1`, `DEV-0X_HANDOFF_seed` (plus the `LEAD-TASK_*` files). The Drive documents are the source of truth for the team documents; this repository carries only a summary (`team/`).
3. **Developers:** DEV-01, DEV-02 and DEV-05 have started and posted Day-0 reports. DEV-03, DEV-04, DEV-06, DEV-07, DEV-08 and DEV-09 start when the founder pastes their prompts (DEV-09 and DEV-04 first: DEV-09's M1 — validator, test runner, safe unpack — is due 2026-12-09, and DEV-04's M1 freezes the shared bucket contract ICI v0.1 within 48 hours). Milestone M1 for everybody else is due 2026-12-10.
4. **ADR-011** (where the law is silent: declared default, visible alternative, CA question) was accepted on 2026-12-08 and sent to all developers; DEV-04 was asked to reserve the matching slots in ICI v0.1.

## What the Team Lead does on every "Continue"
1. List Drive for new files (COMPLETED-TASKS, REPORTS, QUESTIONS, 05-BLOCKERS) since the last pass. 2. Triage: blockers, questions, deliverables, reports. 3. For each deliverable: download to a quarantine directory, verify the manifest, run the standard checks and the pack's tests and mutation checks, review contracts, sources and claims, write `LEAD-REVIEW_*` into `09-CODE-REVIEW`. 4. Answer questions (`LEAD-A_*`). 5. Merge accepted work into the master tree, build `TAXDESK_MASTER_<yyyymmdd>_r<N>.zip` and a bundle, update `MASTER_MANIFEST.json` and `INTEGRATION_LOG.md`. 6. Tell the founder which zip or commit to push (with the commands).

## Open items
- **Kits (not in this repository):** a workbook builder/importer for the independent CA (12 ITR-form cases + 30 golden cases, inputs only) and a kit for the MySQL + Nginx TLS capacity run were built in an earlier working session but never delivered, so they are not here. They will be re-specified and rebuilt by the developers in Sprint 2 (DEV-09 and DEV-04). Interim for the CA: `taxdesk/itr_forms/review_forms.py packet`. The capacity run still needs the founder's real Linux machine; no capacity claim exists and none is made for 100,000 users.
- **5.6.0 backlog:** fix F-1 (MySQL evidence gate for a new JAR) and F-2 (record-key folder mode 700); merge accepted rule packs; Java ports against the packs' vectors; UI/UX and Hindi/English content.
- **Founder inputs needed:** official ITR-1 and ITR-4 schemas, Act sections, CBDT circulars and the ITR-2 Schedule CG instructions, uploaded to `07-MASTER-SOURCE/OFFICIAL-INPUTS/`; an independent CA (the founder cannot fill the cases himself); a real Linux machine for the capacity test.

## Gotchas found while testing the push (keep in mind for every master zip)
- `taxdesk/java_result_safety/.gitignore` (part of the sealed package) contains `build/`. Eight tracked files under `taxdesk/java_result_safety/build/` survive only because they were force-added. Whenever a tree is re-created from a zip (Method B in `GITHUB_PUSH_GUIDE.md`) use `git add -A -f` and check the file count. Plain `git add` inside the existing repository is not affected, and the bundle (Method A) is not affected.
- A fresh-clone dry run of both push methods (bundle applied with `git pull --ff-only`; zip method with `git add -A -f`; resulting trees compared with the Team Lead's tree) is part of building every master zip.
- `legacy/statutory_review/` scripts write their result files next to themselves: run them on a copy.

## Rules that never change
Synthetic data only. Never fake approval (0/30 golden cases and 0/12 ITR-form cases stay as they are until an independent CA has filled them). Never modify the sealed 5.5.0 baseline except through an approved patch. Never claim capacity for 100,000 users. This repository is public: no real data, no secrets. The Team Lead does not push to GitHub and does not write project code.
