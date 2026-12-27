# Core Pack Gap Sweep (`contrib/R11/GAP_SWEEP.md`, WP B08)

Covers the 7 core FY2025-26 packs (`SALEXEMP`, `SALPERQ`, `HPOS`, `SETOFF`, `DEDVIA`, `LIABILITY`, `SURCHARGE`), separating **LEGAL-READING / EXTERNAL** gaps from **MODELLING** gaps and contract-level items. Zero silent changes to frozen `RETURN_INPUT_V1` or `ICI_0_1`.

| Pack | Gap ID | Class | Decision | Rationale / Reference |
|---|---|---|---|---|
| `SALEXEMP_FY2526` | `G-SAL-01` | Legal reading | DEFERRED (`H-1`/`F02`) | Bare Gazette PDFs not directly read; `ITA_2025` `UNMAPPED`. |
| `SALEXEMP_FY2526` | `G-SAL-02` | Contract v1.1 | DEFERRED (`A07`/`A16`) | `RETURN_INPUT_V1` scalar `lta_claimed`/`other_exemptions`; pack fails closed (`SCOPE_BLOCKED`). |
| `SALEXEMP_FY2526` | `G-SAL-03` | Modelling | DEFERRED (M3) | Rule 2BB niche allowances + `s.10(10B)` retrenchment stay fail-closed. |
| `SALEXEMP_FY2526` | `G-SAL-04` | Boundary | NOT_A_GAP | Employer perquisites live in `SALPERQ_FY2526` by design. |
| `SALEXEMP_FY2526` | `G-SAL-05` | Privacy | NOT_A_GAP | Form 16 TAN/PAN intentionally omitted from synthetic packs (`H17`). |
| `SALEXEMP_FY2526` | `G-SAL-06` | Data input | DEFERRED (A12) | Prior-year leave encashment relies on user-declared prior exempt sum. |
| `SALPERQ_FY2526` | `G-PERQ-01` | Legal reading | DEFERRED (`H-1`/`F02`) | Rule 3(7) / `s.17(2)(vii)` `SECONDARY_SOURCE` only. |
| `SALPERQ_FY2526` | `G-PERQ-02` | Modelling | DEFERRED (M3) | `s.17(2)(viia)` Rule 3B compounding accretion fails closed (`PERQUISITE_NOT_MODELLED`). |
| `SALPERQ_FY2526` | `G-PERQ-03` | Contract v1.1 | DEFERRED (`A07`) | `RETURN_INPUT_V1` lacks RPF/meals/gift voucher fields. |
| `SALPERQ_FY2526` | `G-PERQ-04` | Modelling | DEFERRED (M3) | Remaining Rule 3 perquisites (RFA, motor car, loans, club) fail closed. |
| `SALPERQ_FY2526` | `G-PERQ-05` | Boundary | HANDLED (`B01`) | Non-employer gifts moved to `rulepacks/OSRC_FY2526/`. |
| `HPOS_FY2526` | `G-HPOS-01` | Legal reading | DEFERRED (`H-1`/`F02`) | Rules `OFFICIAL_SUMMARY_READ`/`SECONDARY_SOURCE`; `0/30` golden CA sign-offs. |
| `HPOS_FY2526` | `G-HPOS-02` | Contract | NOT_A_GAP | Assembler projects `SCOPE_BLOCKED` into `COMPUTE_RESULT_V1` envelope. |
| `HPOS_FY2526` | `G-HPOS-03` | Modelling | DEFERRED (M4) | `>2` house properties / mixed loan purpose stay safely `SCOPE_BLOCKED`. |
| `HPOS_FY2526` | `G-HPOS-04` | Boundary | HANDLED (`B01`) | `s.115BBJ` online gaming & `s.56(2)(x)` gifts handled in `OSRC_FY2526` (immovable gifts blocked). |
| `HPOS_FY2526` | `G-HPOS-05` | Contract v1.1 | DEFERRED (`A07`) | Frozen v1.0 lacks `other_sources.unmodelled_category`. |
| `DEDVIA_FY2526` | `G-01` | Contract v1.1 | DEFERRED (`A07`) | Frozen v1.0 lacks full Chapter VI-A breakdown. |
| `DEDVIA_FY2526` | `G-02`–`G-04` | Legal reading | DEFERRED (`H-1`/`ADR-011`) | `EXCERPT`/`SECONDARY_SOURCE`; `ORDER_DEPENDENT` alternatives emitted. |
| `DEDVIA_FY2526` | `G-06` | Year param | HANDLED (`A15`) | `period_registry.py` keeps `TY2026-27` `SCOPE_BLOCKED` pending `F01`. |
| `DEDVIA_FY2526` | `G-07` | Boundary | HANDLED (`B09`/`B13`) | `RESIDENCY_FY2526` and `CLUBBING_FY2526` (HUF notes) now exist as side packs. |
| `DEDVIA_FY2526` | `G-08`–`G-09` | Modelling | DEFERRED (M3) | Niche sections (`80JJAA`, `80GGA`, `80QQB`, `80RRB`) and LIC sum-assured ratio remain fail-closed / INFO. |
| `LIABILITY_FY2526` | `G-LIAB-01` | Legal reading | DEFERRED (`H-1`) | Only `R-LIAB-04` (`s.288A/288B`) marked `VERIFIED_FROM_PRIMARY`. |
| `LIABILITY_FY2526` | `G-LIAB-02` | Integration | VERIFIED_IN_A03 | `G25` surcharge now in scope; `ORDER_DEPENDENT` notes preserved (`ALLOWED_WARNING_CODES = frozenset()`). |
| `LIABILITY_FY2526` | `G-LIAB-03` | Boundary | HANDLED (`B09`/`B11`) | Standalone `RESIDENCY_FY2526` and `AGRI_FY2526` packs built; wiring awaits Lane A integration (`A16`). |
| `LIABILITY_FY2526` | `G-LIAB-04` | Contract | OPEN (`ICI_0_2`) | Frozen `ICI_0_1` merges dividends into `other_sources.normal_rate` (see `REVIEW_F05.md`). |
| `SURCHARGE_FY2526` | `G-SUR-01` | Legal reading | DEFERRED (`H-1`/`F02`) | First Schedule bare PDF not opened; `RD-SUR-01..02` `NEEDS_VERIFICATION`. |
| `SURCHARGE_FY2526` | `G-SUR-02`–`G-SUR-04` | Modelling | OPEN (`F05`) | Standalone `L_SPECIAL_FLAT_RATES["DIVIDEND"]="0.30"` finding logged in `REVIEW_F05.md`. |
| `SURCHARGE_FY2526` | `G-SUR-06` | QA hygiene | HANDLED (`E01`) | `qa/namespaces.json` updated in `E01`. |

Note: Core pack source files are unchanged in `B08`; existing golden/matrix checks (`124` dual-matrix cases, `0` disagreements) remain valid.
