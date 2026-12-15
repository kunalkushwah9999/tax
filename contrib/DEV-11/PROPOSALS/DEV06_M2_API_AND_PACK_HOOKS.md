# Proposal for Stage B / M2 Side Endpoints & Cross-Team Pack Hooks (`N4`)

Protected `app/` (`R18`) and pack team directories (`F-A`: `DEV-01..05`) remain untouched until packs land on `main` (`N6`).

1. **`app/api/openapi.json` & `permissions.json` (`DEV-06` / Maintainer Proposal):**
   - Add side endpoints outside ADR-012 compute path:
     - `POST /api/v1/returns/{return_id}/docchk`
     - `POST /api/v1/returns/{return_id}/checklist`
     - `POST /api/v1/returns/{return_id}/recon-ais`
     - `POST /api/v1/returns/{return_id}/notice-triage`
     - `POST /api/v1/returns/{return_id}/itr-form` (or populate additive `ComputeResult.form_selection` per `COMPUTE_RESULT_V1/proposals/v1_1/`)
   - Permissions: read/evaluate mapped identically to `compute:return` (`INDIVIDUAL` own workspace; `FIRM_OWNER`/`FIRM_ADMIN` all firm returns; `STAFF` assigned clients only; `PLATFORM_OPS` denied).
2. **`rulepacks/SETOFF_FY2526/` (`DEV-03` Proposal):**
   - Support non-zero `heads.capital_gains.normal_rate` cleanly (currently emits `INPUT_REJECTED` `CG_NORMAL_RATE_UNSUPPORTED` on frozen `ICI_0_1/examples/valid/V07_single_new_all_special_buckets.json`) once the `CG` head pack lands.
3. **`rulepacks/SALEXEMP_FY2526/` & `rulepacks/LIABILITY_FY2526/` (`DEV-05` & `DEV-04` Proposals):**
   - `SALEXEMP_FY2526`: expose additive optional perquisite (`17(2)`), allowance (`10(14)`), gratuity (`10(10)`), and leave encashment (`10(10AA)`) schedule inputs for `SALPERQ`.
   - `LIABILITY_FY2526`: add M2 surcharge hook (`total_income > 50,00,000.00`) + `111A`/`112`/`112A` 15% surcharge cap + agricultural partial integration hook when `SURCHARGE` and `OSRC` land.
