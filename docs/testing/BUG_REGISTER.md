# Discovered & Repaired Bug Register (`docs/testing/BUG_REGISTER.md`)

All bugs below were discovered by executing real HTTP simulation & regression tests in Phase 23 (`simulate_1950_cases.py`, seed `20261224`).

| Bug ID | Severity | Affected Module / Route | Failing Input / Repro | Expected vs Actual (Pre-Fix) | Root Cause & Fix | Regression Test | Status |
|---|---|---|---|---|---|---|---|
| `BUG-P23-01` | **HIGH** | `autoca/backend/verifier.py:classify_tax_case` (`POST /api/v2/compute/verified`) | `{"period":"FY2099-00","return_data":{}}` | Expected `422` (`ValueError`); Actual **`200`** silently using `FY2025-26` (`ITA_1961`) | `else "ITA_1961"` fallback accepted unknown tax periods. Replaced with strict allowlist raising `ValueError` -> HTTP `422`. | `test_verifier_dual_engine.py:test_08` + `INV-022/052/082/112/142` | `FIXED` |
| `BUG-P23-02` | **HIGH** | `autoca/backend/server.py`, `autoca/backend/py_verifier_v2.py` (`/compute`, `/compute/verified`, `/dag/execute`) | `{"period":"FY2025-26","return_data":{"employers":[{"gross_salary":"-100.00"}]}}` | Expected `422`; Actual **`200 VERIFIED_AUTOMATED`** silently clamping salary to `0.00` | `max(0, ...)` masked negative salary inputs. Added strict `_validate_non_negative_salary()` in `server.py` (all 3 routes) and negative check in `py_verifier_v2.py` (while allowing negative business/CG losses). | `test_verifier_dual_engine.py:test_08` + `INV-009/019/029/...` | `FIXED` |
| `BUG-P23-03` | **MEDIUM** | `autoca/backend/verifier.py:cross_verify_return` | `POST /api/v2/compute/verified` with `return_input_v1` containing dict `period: {"act":"ITA_1961","income_fy":"2025-26"}` | Expected `200`; Actual `422` after `BUG-P23-01` strictness exposed `str(dict)` | Unpacked `dict` `period` (`income_fy`/`tax_year`/`act`) before normalizing, while keeping invalid strings rejected. | `test_verifier_dual_engine.py:test_06` | `FIXED` |

Note: Earlier session bugs (`DR-001..DR-024`, incl. `STAFF` delete `403`, AIS comma salary under-reporting, Form 16 `"metro_city": "false"`, PDF parser silent zeroing, `G29` `UNKNOWN` gate, `verify_review` Unicode digits/self-approval) are documented in `docs/agent/DECISIONS.md`.
