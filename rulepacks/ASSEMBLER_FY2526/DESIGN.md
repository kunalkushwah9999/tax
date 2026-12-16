# DESIGN - ASSEMBLER_FY2526

## Architecture

`ASSEMBLER_FY2526` acts as a pure, stateless, deterministic orchestrator connecting contracts and rulepacks without duplicating tax law formulas inside orchestration code.

```
  Input (RETURN_INPUT_V1 / {return_input, salary_perquisites, chapter_via} / {ici})
     │
     ├─► Stage 0: Parse strictly (no floats, no dup keys, bounds from rules.json)
     │             Verify scope gates (residency, screening flags, fact_status completeness)
     │
     ├─► Stage 1 (Head Packs):
     │     ├─► SALPERQ_FY2526  (NEW / OLD / DUAL) -> s.17(2) perquisites + ADR-011 alternative_total
     │     ├─► SALEXEMP_FY2526 (NEW / OLD / DUAL) -> salary.net + warnings + workings
     │     └─► HPOS_FY2526     (per regime)       -> house_property.aggregation_amount + other_sources
     │
     ├─► Stage 2 (Set-Off):
     │     └─► SETOFF_FY2526   (on ICI 0.1 pre-setoff doc) -> absorbed losses & carry_forward_out
     │
     ├─► Stage 3 (Deductions):
     │     └─► DEDVIA_FY2526   (on post-setoff heads + chapter_via claims + 80TTA/80TTB auto map)
     │         └─► emits allowed deductions + ADR-011 alternatives (alternative_total)
     │
     ├─► Stage 4 (Liability):
     │     └─► LIABILITY_FY2526 (on final ICI 0.1) -> slab, 87A rebate, marginal relief, cess, total_tax
     │         └─► If ORDER_DEPENDENT / READING_AMBIGUOUS -> second LIABILITY pass on alternative_total
     │
     └─► Stage 5 (Canonical Output):
           └─► Assemble COMPUTE_RESULT_V1, pin live MANIFEST.sha256 digests, validate via COMPUTE_RESULT_V1
```

## Isolation & Correctness Guarantees

- Downstream modules are loaded via `importlib.util` with unique `sys.modules` prefixes (`taxdesk_asm_*`) so sibling `reference_model` modules never overwrite each other's module dictionary entries.
- Input dictionaries are deep-copied (`json.loads(json.dumps(...), parse_float=Decimal)`) so callers' objects are never mutated.
- Every legal limit (std deduction, 80TTA/80TTB caps, surcharge cap, age cutoffs, slab rates) lives in the downstream rulepacks or `rules.json`; `reference_model.py` contains only wiring and `COMPUTE_RESULT_V1` projection.
