# Guide: Adding a New Rulepack to `integration/engine/config.json`

Status: **DRAFT_UNAPPROVED** (`integration/engine/`, maintained by `DEV-11`).

## 1. Pre-Condition: Pass `pack_intake.py` First

Before registering any incoming pack in `integration/engine/config.json`, run the read-only intake gate cleanly from repository root:

```cmd
python -I -B integration\engine\pack_intake.py rulepacks\<PACK_ID>
```

Every check (`1_LAYOUT` through `7_OUTPUT_CONTRACTS`) must output `PASS`.

## 2. Zero-Code-Change Rule for a Plain `HEAD` Pack

`Orchestrator` (`integration/engine/orchestrator.py`) reads all contract paths, pipeline entries, stages, and contiguous `order_index` slots **dynamically** from `integration/engine/config.json` and enforces `PACK_MANIFEST_V1` + `MANIFEST.sha256` on startup.

For adding a **plain `HEAD` stage pack** into the pinned startup manifest & verification bundle:

1. **No Python change is required in `integration/engine/`** (`orchestrator.py`, `worker.py`, `golden_runner.py`, and `router.py` inspect `config.json` dynamically).
2. Edit `integration/engine/config.json` `"pipeline"` array:
   - Insert the new entry with `"stage": "HEAD"` before the `"SETOFF"` stage (ADR-012 monotonic order: all `HEAD` entries precede `SETOFF` -> `DEDVIA` -> `LIABILITY`).
   - Example:
     ```json
     {"dir": "rulepacks/<PACK_ID>", "stage": "HEAD", "order_index": 2, "fn": "run", "contract_ver": "0.1"}
     ```
   - Renumber subsequent `SETOFF`, `DEDVIA`, and `LIABILITY` entries so `"order_index"` stays contiguous (`0, 1, 2, 3, 4, 5, ...` matching exact array indices per `PACK_MANIFEST_V1`).
3. Verify `Orchestrator` startup binding & digest stability:
   ```cmd
   python -I -B -m unittest discover -s integration\engine -p "test*.py"
   ```
   *(Update `integration/engine/test_engine.py` count assertion if `len(orch.pack_ref_list)` checks `== 5` -> exact new count, and rebuild `integration/MANIFEST.sha256` with `integration\make_manifest.py --dir integration`.)*

## 3. When Data Wiring *Does* Change (`ASSEMBLER_FY2526` + Contracts)

Config registration alone pins the pack's `MANIFEST.sha256` and `bundle_sha256` inside `ENGINE_PROTOCOL_V1`. Passing new income fields from user requests into a new head pack and merging its `results` into `SETOFF` / `COMPUTE_RESULT_V1` additionally follows the `N4` contract & `ASSEMBLER` wiring step in `contrib/DEV-11/WIRING_PLAN.md`.
