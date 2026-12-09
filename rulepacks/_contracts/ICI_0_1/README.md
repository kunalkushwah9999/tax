# ICI_0_1 - Income Components Interface 0.1 (contract pack, owner DEV-04)

Status `DRAFT_UNAPPROVED`. This is the contract that lets the income packs of DEV-01, DEV-02, DEV-03 and the liability pack of DEV-04 plug together. Read `SPEC.md` first, then `CHANGELOG.md` and `OPEN_QUESTIONS.md`.

## Files

| File | What it is |
|---|---|
| `SPEC.md` | The frozen meaning of every field, the rules R-ICI-01 .. R-ICI-12, the finding codes. |
| `ici.schema.json` | Hand-written JSON-Schema-style definition plus `x-parameters` (enumerations and the few legal parameters, each with a source id). |
| `reference_model.py` | The validator: `validate(doc)`, `compute(doc)`, `age_category_for(dob, period_end)`, `is_money(value)`, `PackInputError`. |
| `examples/valid`, `examples/invalid`, `scenarios.json` | 17 valid and 22 invalid examples, each invalid one with exactly one defect and its reason. |
| `test_pack.py` | `unittest` suite incl. property tests with seed 20261206. |
| `check_mutations.py` | Plants single-line defects in a temporary copy and requires every mutant to fail a test. |
| `mutation_results.json`, `MANIFEST.sha256` | Written by code, not typed. |
| `sources.json`, `OPEN_QUESTIONS.md`, `pack.json` | Sources with honest reading levels, open questions, pack header (all claims false). |

## Run (Python 3.10+, standard library only)

```
cd rulepacks/_contracts/ICI_0_1
python3 -m unittest -v
python3 check_mutations.py mutation_results.json
```

## Use

```python
import json, reference_model as rm
findings = rm.validate(json.load(open("my_ici.json")))      # list of findings; empty list = clean
report = rm.compute(doc)["results"]                         # {"valid": ..., "errors": [...], ...}
```

A consumer must reject a document with any `ERROR` finding and must return `SCOPE_BLOCKED` when it meets a warning it cannot honour (`SET_OFF_PENDING`).

Nothing here computes tax and nothing here is approved, verified by a CA, filing-ready or production-ready.
