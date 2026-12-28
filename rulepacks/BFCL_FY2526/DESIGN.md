# BFCL_FY2526 - DESIGN

## Architecture
- **Single-responsibility module (`reference_model.py`):** Validation (`_validate_and_normalize`), pure deterministic plan evaluator (`_run_plan`), ADR-011 alternative detector (`_collect_warnings_and_alternatives`), JSON wrapper (`run_json`), and Section 8 adapters (`from_return_input`, `to_ici_part`).
- **Parameter discipline:** Every legal rule and policy limit is read via `_get_param(params, param_id)` with zero fallback defaults; deleting any parameter fails closed with `MISSING_PARAMETER`.
- **Two conservation invariants asserted inside `_run_plan`:**
  1. `gross_eligible_cg - bfcl_set_off_total == net_eligible_cg`
  2. `bf_loss_brought_forward_total + current_year_loss_added_total == bfcl_set_off_total + bf_loss_expired_before_current + bf_loss_forfeited_belated + bf_loss_expired_end_of_current + carry_forward_out_total`

## Order Independence & Determinism
- Input `brought_forward_losses` list is sorted deterministically by `(loss_ay_start, loss_type, id)` before set-off so array shuffling leaves outputs identical (`id` uniqueness is enforced).
- All monetary arithmetic uses `decimal.Decimal` (`0.01` exact paise) via exact addition/subtraction with zero intermediate float conversions.
