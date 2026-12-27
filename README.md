# TaxDesk — Indian tax-preparation startup (synthetic-data stage)

TaxDesk is being built as a fast, auditable tax-preparation product for individuals and Chartered Accountants in India. **Everything here is synthetic-data engineering work. Nothing is approved by an independent CA, nothing files a return, nothing takes payment, and no scale claim is made.** Independent approvals stand at **0 of 30** golden cases and **0 of 12** ITR-form reviewer cases.

## What is in this repository

| Folder | What it is |
|---|---|
| `taxdesk/` | **Sealed baseline, TaxDesk 5.5.0** — delivery `tax_platform_startup_v1_8` (SHA-256 `82b8d5da…658b`), 740 files, byte-identical to that zip. The delivery is cumulative: it already contains everything from v1_3 to v1_7. Java 17 web app (JDK only) with a vanilla JS UI, Python tooling, MySQL profiles, tests, release/Android/cloud templates. Start with `taxdesk/START_HERE.md`. Changed only through an approved patch. |
| `legacy/` | The standalone listed-equity `statutory_review` module from the old 3.0.0 root, kept byte-identical for reference (see `legacy/README.md`). Unapproved; not connected to the application. |
| `rulepacks/` | Contracts (`ICI_0_1`, `ICI_0_1_1`, `RETURN_INPUT_V1`, `COMPUTE_RESULT_V1`, `PACK_MANIFEST_V1`, `ENGINE_PROTOCOL_V1`) and `FY2025-26` rulepacks (`HPOS`, `SALEXEMP`, `SETOFF`, `DEDVIA`, `LIABILITY`, `ASSEMBLER`). |
| `contrib/` | Per-developer reports, handoffs, and proposal notes (`contrib/DEV-01` .. `DEV-11`). |
| `team/` | Governance, ADRs (`ADR-011`, `ADR-012`, `ADR-014`), and workflow specs for the 11-developer team (zips + `neon/work` branch). No Google Drive is used. |

## Honest status (2026-12-08)

- **Product:** prepares salary and ordinary interest for a resident individual, FY 2025-26 / AY 2026-27, synthetic data only. No filing, payment, real identity proofing or deployment.
- **Law and market context:** FY 2025-26 stays under the Income-tax Act, 1961; the Income-tax Act, 2025 applies from tax year 2026-27 (in force 1 April 2026). Rule packs are built to carry both Acts' citations (see `team/README.md`). Form renumbering under the 2025 Act has so far been taken from secondary sources and is marked for verification.
- **Known defects in 5.5.0 (to be fixed in 5.6.0, not hidden):** the MySQL evidence gate cannot open for a new JAR; the application sets the record-key folder to mode 700.
- **Pending production gates:** independent approvals, real identity and recovery, durable backend promotion, deployment, privacy/retention review, verified CA services, source documents, payments, filing/settlement, UX and security tests, scale evidence, broader schedules.
- **Pending review & target runs:** CA review packet workflows (`docs/ca_review/`, `0/30` golden and `0/12` ITR cases approved) and stdlib loopback load runner (`ops/loadtest/`, `NOT_REPRESENTATIVE`; no Oracle VM scale proof yet).

## How the work is organised

One founder (Kunal Kushwah), one **Team Lead** (architecture, standards, gate verification, review -- writes no product code), and **11 AI developers** (`DEV-01` .. `DEV-10` delivering reproducible zips + `DEV-11` working on git branch `neon/work`). Deliverables pass `qa/verify_delivery.py` / Team Lead audit before the founder merges and pushes to `main`. See `team/README.md`.

## Run the baseline

```sh
cd taxdesk
python3 manage.py doctor      # checks Java 17+, Python 3.10+, files
python3 manage.py start       # http://127.0.0.1:8788 — use synthetic data only
```

Run exactly ONE instance (sessions and counters are process-local). Behind a proxy use the shipped Nginx templates (they set `X-Real-IP`).

## Pushing and updating

Only the founder pushes to GitHub: see `GITHUB_PUSH_GUIDE.md`. `HANDOFF.md` says what happened last and what comes next; `INTEGRATION_LOG.md` and `MASTER_MANIFEST.json` record what each master round contains.
