# U5 Handoff - Known-Gap Burn-Down (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. Where Proposals Live for Other Teams

- `contrib/DEV-11/PROPOSALS/DEV01_DEDVIA_INTAKE_AND_M2_FIX.md` -> `DEV-01`
- `contrib/DEV-11/PROPOSALS/EXTERNAL_H_M_GAPS_DEV07_DEV09_DEV06.md` -> `DEV-06`, `DEV-07`, `DEV-09`, CA/Team Lead

## 2. How to Verify Fixed Gaps

```cmd
python -I -B integration\tests\check_mutations.py
python -I -B integration\engine\check_pack_intake_mutations.py
integration\prepush.cmd
```

## 3. Next Task

- **`T1` — Full End-to-End HTTP Regression (`30` golden + `12` ITR):** Build standalone E2E HTTP suite hitting a real server (`POST /api/v1/compute` AND full stored-return flow with `ETag`/`If-Match` & idempotency replay) across all `30` golden and `12` ITR cases, plus `>= 20` mutants.
