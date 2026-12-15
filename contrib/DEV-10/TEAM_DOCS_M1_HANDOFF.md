# Team Docs & ADR-014 Handoff (`TEAM_DOCS_M1`) - DEV-10

Status: **DRAFT_UNAPPROVED** (`team/` governance patch & Stage A architecture ADR).

## 1. How to Review & Apply (`cmd.exe` / POSIX `patch`)

1. Verify `Z3` standalone tests, manifest, and mutation suite:
   `python -I -B -m unittest discover -s team -p "test*.py"`
   `python -I -B team\check_mutations.py`
   `python -I -B team\make_manifest.py --check`
2. Test applying the root/team hygiene diff cleanly (dry-run first, then apply during `Z3` merge):
   `patch --dry-run -p0 -i team\DOC_HYGIENE.patch`
   `patch -p0 -i team\DOC_HYGIENE.patch`
3. Inspect `team\ADR-014_stack-decision.md` (Owner: Founder).

## 2. Important Merge Notes & Known Traps

- **Do NOT Include Unmodified Pre-Existing Files:** `DEV-10_TEAM_DOCS_M1_r1.zip` excludes pre-existing `team/README.md`, `ADR-011*`, and `ADR-012*` so extracting the zip onto a master working tree never blocks `DOC_HYGIENE.patch` from applying cleanly to `team/README.md`.
- **UTF-8 Context in `.patch` (`DEC-TM-02`):** Exact original UTF-8 em-dashes/ellipses/arrows remain on `-` deletion lines in `team/DOC_HYGIENE.patch` so `patch -p0` succeeds with zero fuzz.
- **Top 3 Review Items:** (1) `patch --dry-run -p0` exits `0` across all 4 docs, (2) zero Drive / 9-dev wording remains in patched outputs, and (3) `ADR-014` risks & measured Stage B revisit triggers match founder ownership.
