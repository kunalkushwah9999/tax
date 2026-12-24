# TaxDesk Backlog (`docs/agent/BACKLOG.md`)

Priorities: `P0` (security / correctness / Slice 1 gate), `P1` (Slice 1 core UX & admin controls), `P2` (hardening & follow-up), `FUTURE` (strictly parked until Slice 1 passes all acceptance gates).

## Active Slice 1 Items (Salaried Individual)

| ID | Priority | Problem | Business Impact | Dependencies | Acceptance Criteria | Status |
|---|---|---|---|---|---|---|
| `SL1-01` | `P0` | No automated `Route × Role × Own/Other/Anon` authorization matrix enforcing all `router.py` routes. | Silent BOLA/BFLA regression if a new route omits `_require_permission` or scoping. | `router.py`, `app/api/permissions.json` | Static AST/source extraction matches every route in `router.py`; missing route fails test; dynamic tests exercise `ANON`, `INDIVIDUAL` (own & other), `FIRM_OWNER`, `FIRM_ADMIN`, `STAFF` (assigned & unassigned), and `PLATFORM_OPS`. | `DONE` |
| `SL1-02` | `P0` | `store.py:list_clients` unescaped SQL `LIKE` wildcards (`%`, `_`). | Prefix filter `q=%` dumps every tenant client instead of matching literal `%`. | `store.py:1044` | `ESCAPE '\\'` applied; test verifies `q=%` and `q=_` match only literal prefixes. | `DONE` |
| `SL1-03` | `P0` | `store.py:import_clients_csv` allows formula-injection prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`). | Spreadsheet formula execution risk when staff exports/opens client lists in Excel/Sheets. | `store.py:1110` | Dry-run and commit reject leading formula chars (`INVALID_FORMULA_PREFIX`) cleanly without altering valid names. | `DONE` |
| `SL1-04` | `P1` | `get_ops_metrics()` missing `registered_users_total`, `active_users_total`, and `registered_never_used_total`. | Admin dashboard cannot monitor real activation vs dormant signups (Section 3 rule). | `store.py:2040` | Aggregate integer counts only (zero emails/IDs/PII); verified with synthetic active & never-used accounts. | `DONE` |
| `SL1-05` | `P1` | No versioned, non-retroactive Admin Pricing / Credits / Refunds configuration or CA Assist quote calculation. | Future price/credit changes risk mutating historical quotes/transactions; no transparent formula check. | `store.py`, `router.py`, `DECISIONS.md` (`DR-003`) | Append-only `pricing_versions`, `credit_ledger`, `ca_assist_quotes`, `refund_records` tables; `Decimal`/integer-paise exact math; formula `CA fee + platform fee - eligible credit` (no AI-agent fee, decline = `Rs 0.00`); updating pricing version NEVER modifies historical quotes; `PLATFORM_OPS`-only admin writes; `authz` matrix updated. | `DONE` |
| `SL1-06` | `P1` | `web/` lacks `Haan / Nahi / Pata nahi` PhonePe-style 3-button intake toggles (Section 3). | Ordinary salaried taxpayers overwhelmed by checkboxes; uncertain answers risk silent zeroing. | `web/index.html`, `web/src/*`, `web/messages/{en,hi}.json` | Large touch-target (`>= 44px`) `Haan / Nahi / Pata nahi` buttons for core Slice 1 screening/completeness questions; `Pata nahi` explicitly preserves `UNKNOWN` / `deduction_inventory_complete=false`, NEVER silently zeros; EN/HI parity preserved. | `DONE` |
| `SL1-07` | `P1` | `web/` lacks Financial What-If preview with required disclaimer (`"Suggestion only, not professional advice"`). | Users need clear non-advisory scenario check without a general-purpose chatbot. | `web/index.html`, `web/src/*` | Deterministic local what-if slider/selector (extra 80C / 80CCD(1B) NPS headroom using `BigInt` paise, zero LLM, zero general chatbot); ALWAYS displays exact `"Suggestion only, not professional advice"`. | `DONE` |
| `SL1-08` | `P1` | `web/` lacks CA Assist transparent escalation card, Terms & Conditions + complaint email disclosure, and live Admin Ops Dashboard panel. | Fails Section 3 transparency & launch-blocker checklist. | `SL1-05`, `web/` | Shows CA Assist formula (`CA fee + platform fee - eligible credit`, no AI fee, decline costs `Rs 0.00`), draft Terms & Conditions + complaint email placeholder (`DRAFT_NOT_LAUNCHED`), and `PLATFORM_OPS` dashboard backed by real `/api/v1/ops/*` APIs. | `DONE` |
| `SL1-09` | `P1` | Browser E2E verification of updated `web/` + `integration/platform/server.py` and sealed `taxdesk/` `8788`. | Code-only checks miss layout/console/network/flow bugs. | `SL1-06..08` | Real browser exercised `8788` (sealed Java `5.5.0`) and `8790` (active Slice 1 `web/` + `integration/platform/`); 3 UI defects caught, fixed, and re-verified PASS; `BROWSER_HOST_FACTS` verified. | `DONE` |
| `SL1-10` | `P2` | MySQL 8 integration test & `REPEATABLE READ` lost-update verification. | Production target is MySQL 8; SQLite WAL cannot prove MySQL locking behavior. | Local MySQL 8 instance | Run real MySQL 8 schema & concurrent update tests (BLOCKED in sandbox without MySQL server). | `BLOCKED` |
| `SL1-11` | `P2` | Independent CA sign-off on `30` golden cases and `12` ITR-form cases. | Numeric results must stay gated (`0/30`, `0/12`) until practicing CAs approve. | Human CAs | Verified signed review packets (NEVER fabricated). | `BLOCKED` |
| `SL1-12` | `P2` | Legal review of Privacy Notice, Terms & Conditions, complaint email, and Hindi translation (`hi.json`). | Public launch blocked until counsel approves disclosures & Grievance Officer contact. | Legal counsel | Signed legal disclosures + named officer email. | `BLOCKED` |

## Future Phases (STRICTLY PARKED — Do Not Build Before Slice 1 Gates Pass)
- `FUTURE-01`: GST preparation (`GSTR-1`, `GSTR-3B`, ITC reconciliation) — see separate prototype in `autoca/` (PR #1).
- `FUTURE-02`: Business taxation & presumptive income (`44AD`/`44ADA`).
- `FUTURE-03`: TDS return workflows (`24Q`/`26Q`) & reconciliation.
- `FUTURE-04`: Full CA practice management UI (bulk client portfolios, tasks, multi-org dashboards).
- `FUTURE-05`: Statutory audit workflows & enterprise accounting integrations.
- `FUTURE-06`: WhatsApp Business API notifications (requires official credentials, consent, and explicit approval before any send).
- `FUTURE-07`: Real payment gateway integration & live CA Assist fulfilment (no live payments released).
- `FUTURE-08`: Official CBDT ERI registration & FY 2025-26 / TY 2026-27 ITR JSON utility export once official schemas publish.
- `FUTURE-09`: Verified local PDF/Form 16/AIS/26AS OCR pipeline with human confirmation workflow.
- `FUTURE-10`: `taxdesk/` Java Spring Boot migration (explicitly forbidden without user approval).
