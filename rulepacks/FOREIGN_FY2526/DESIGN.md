# FOREIGN_FY2526 Design (`WP B10`)
Per-country source loop, pure Decimal `ROUND_HALF_UP`, zero hardcoded FX or DTAA treaty rates (caller supplies INR amounts & section `90`/`90A`/`91`). Fail-closed when `form67_filed` is missing.
