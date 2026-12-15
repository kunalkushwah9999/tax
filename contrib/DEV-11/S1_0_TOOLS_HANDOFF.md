# S1.0 Tools Handoff (`integration/` -> `S1.1`)

Updated: 2026-12-15 IST
Branch: `neon/work`

## 1. What S1.1 Must Know

1. `S1.0` delivered two offline stdlib tools under `integration/`:
   - `integration/scan_repo.py` (pre-commit Section `8.3` self-scan)
   - `integration/make_manifest.py` (two-space raw-byte SHA-256 `MANIFEST.sha256` generator and `--check` verifier)
2. Every contract folder starting at `S1.1` (`rulepacks/_contracts/RETURN_INPUT_V1/`) MUST follow Layout `9.3` (`SPEC.md`, `DESIGN.md`, `DECISIONS.md`, `GAPS.md`, `OPEN_QUESTIONS.md`, contract schema / validator / converter, `examples/{valid,invalid}`, discoverable `test*.py`, `check_mutations.py`, `make_manifest.py` or `integration/make_manifest.py`, `MANIFEST.sha256`), plus `contrib/DEV-11/S1_1_*_REPORT.md` and `*_HANDOFF.md`.
3. Never write broken JSON syntax or non-UTF-8 bytes to disk under `examples/invalid/*.json`: keep `examples/invalid/*.json` valid UTF-8 LF JSON (testing schema/value violations), and test malformed JSON syntax, duplicate keys, non-UTF-8 bytes, and CRLF via in-memory strings inside `test*.py`.
4. Before creating `RETURN_INPUT_V1/`, read completely:
   - `taxdesk/golden_cases_v0.json` (all 30 golden cases + screening flags — read-only, never populate expected answers)
   - `DEDVIA_FY2526` and `SETOFF_FY2526` and unpacked legacy `HPOS` / `LIABILITY` input shapes in scratch
   - `rulepacks/_contracts/ICI_0_1/SPEC.md` (reference pattern for contract validators)

## 2. Exact Commands (`cmd.exe` from `<repo>`, R20)

- Run `S1.0` tests and mutation check:
  - `python -I -B -m unittest discover -s integration\tests -p "test*.py"`
  - `python -I -B integration\tests\check_mutations.py`
  - `python -I -B integration\make_manifest.py --dir integration --check`
- Pre-commit self-scan across changed/added/untracked files:
  - `python -I -B integration\scan_repo.py`
- Verify explicit folder:
  - `python -I -B integration\scan_repo.py <folder>`

## 3. Traps & Constraints Carrying Into S1.1

1. **`scan_repo.py` vs `qa/vd_scan.py` on placeholder PANs:** `integration/scan_repo.py` allows the four Section `8.3` / `R4` placeholder PANs while flagging any other PAN. Note that `qa/vd_scan.py` still flags placeholder PAN literals in pre-existing repo checks (`S0` baseline finding). Construct any runtime PII test strings dynamically via concatenation in `.py` test files.
2. **Zero bare floats in Python (`8.3`):** Avoid `float(...)`, float literals, and `: float` annotations without `# not money` on that exact line. Money values are JSON strings with exact two decimals (`"0.00"`).
3. **`PRIMARY_TEXT_READ` in `sources.json`:** Any entry with `reading_level == "PRIMARY_TEXT_READ"` MUST carry a non-empty `date_read` / `date read` string, and `reading_level` must belong strictly to the six `R9` levels.
4. **Line endings (`* -text`):** Write all files with UTF-8 + LF (`\n`). Regenerate `MANIFEST.sha256` after the last edit inside any folder before running tests or committing.
5. **Windows non-Store Python & missing JDK:** On this Windows host, invoke the user-local Python 3.14.3 interpreter directly when Store alias intercepts PATH `python`; `java` remains absent (`Q11-001`, blocking at `S5` only).
