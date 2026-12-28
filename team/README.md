# team/ -- how the 11-developer programme is run

This repository is **public**. Working architecture decisions (`ADR-011`, `ADR-012`, `ADR-014`), workflow norms, and per-developer specs live in git (`team/` and `contrib/DEV-XX/`) rather than any external cloud folder (no Google Drive is used).

## Roles

| Who | Does |
|---|---|
| Founder (Kunal Kushwah) | decides; supplies official inputs; arranges the independent CA; is the **only one who pushes to GitHub** |
| Team Lead | architecture, standards, review, integration; writes **no project code** |
| DEV-01 .. DEV-10 | module specialists delivering isolated, gate-checked zips (`DEV-0X_<UNIT>_M#_r#.zip`) |
| DEV-11 | integration, Stage A platform/engine/contracts, working on branch `neon/work` |

Review pairs (maker ↔ checker): DEV-01 ↔ DEV-02, DEV-03 ↔ DEV-04, DEV-05 ↔ DEV-06, DEV-07 ↔ DEV-08, DEV-09 ↔ Team Lead.

## Sprint 1 assignments (milestone M1 due 2026-12-10; DEV-09's M1 due 2026-12-09)

| Developer | Work |
|---|---|
| DEV-01 .. DEV-10 | module specialists delivering isolated, gate-checked zips (`DEV-0X_<UNIT>_M#_r#.zip`) |
| DEV-11 | integration, Stage A platform/engine/contracts, working on branch `neon/work` |
| DEV-02 | `CG_FY2526` (capital gains, core and extended), virtual digital assets and ESOP |
| DEV-03 | `PRES_FY2526` (presumptive income), `TRADER_FY2526`, `SETOFF_FY2526` |
| DEV-04 | `ICI_0_1` (shared bucket contract) and `LIABILITY_FY2526`, `COMPLIANCE_FY2526` |
| DEV-05 | `DOCCHK_FY2526` (document checklist), `DOCS_CANON`, `RECON_AIS` |
| DEV-06 | `CA_DOMAIN`, persistence and API, `NOTICES` |
| DEV-07 | `PRIVACY_DPDP`, `SEC_TESTS`, `IDENTITY_SPEC` |
| DEV-08 | `PAY_ADAPTER`, `ITR_JSON`, `ERI_ADAPTER` |
| DEV-09 | validator, test runner and safe unpack; master builder, differential harness and case generator; `PLATFORM_OPS` |

## Decisions in force (summary)

- **One master tree, one owner per folder:** `rulepacks/<PACK_ID>/` belongs to the pack's developer, `contrib/DEV-0X/` to that developer, `taxdesk/` is sealed.
- **The contract is the hand-derived test vector.** A Python reference implementation comes first; the Java port follows in Sprint 2 against the same vectors.
- **Money** is a string with two decimals, computed with `Decimal`. **No legal constant in code:** every parameter is stored by period with a citation under both the 1961 Act and the 2025 Act.
- **Status vocabulary:** `DRAFT_UNAPPROVED`, `CALCULATED_UNAPPROVED`, `SCOPE_BLOCKED`. All claim flags (filing-ready, independently approved, official-utility verified, scale measured, public release) stay **false**.
- **Result envelope:** `pack_id`, `pack_version`, `status`, `results`, `workings`, `warnings`, `scope_blocked`.
- **ICI 0.1.0 — the Income Components Interface** (`rulepacks/_contracts/ICI_0_1/`, owned by DEV-04) is accepted and frozen (2026-12-09). It carries amounts, never tax. Buckets: `STCG_111A`, `LTCG_112A`, `LTCG_112_NO_INDEX`, `LTCG_112_INDEXED_OPTION`, `VDA_115BBH`, `WINNINGS_115BB`.
- **[ADR-012](ADR-012_set-off-ownership.md):** who sets off what — head packs net their own head, CG owns all capital-loss handling, SETOFF_FY2526 owns set-off between heads and carry-forward, LIABILITY refuses negative heads.
- **[ADR-011](ADR-011_order-dependent-results.md):** where the law is silent, the ordering is a declared parameter with a stated default; if the alternative changes tax the result says so (`ORDER_DEPENDENT`), and the CA gets a question with both numbers.

## Review loop

`DEV-01` .. `DEV-10` package reproducible unit zips (`DEV-0X_<UNIT>_M#_r#.zip`), and `DEV-11` commits to branch `neon/work`. Every submission passes automated gate checks (namespace check, manifests, unittest discovery, mutation suites, hygiene scans) and Team Lead review (`ACCEPT`, `ACCEPT_WITH_CHANGES`, `REWORK`, or `HOLD`). Accepted work is merged into `main` only by the founder (`../GITHUB_PUSH_GUIDE.md`). Independent CA approvals stand at 0/30 golden cases and 0/12 ITR-form cases.
