# TAXDESK RELAY HANDOFF - LATEST (worker R8, 17 Dec 2026, checkpoint C2)

Read this first and continue from the first unchecked item. Overwrite this file after every unit.

## 0. Rules that never change
- NEVER write "CA approved", "CA verified" or any independent approval. Independent CA counts stay 0/30 (golden)
  and 0/12 (ITR-form) until a real independent CA signs. All claim flags stay false. Synthetic data only.
- Founder (17 Dec 2026): CA sign-off must NOT block work. Automate so a CA is needed only for extreme complexity
  or where law requires one. AUTO_CLEARED means "passed independent machine assurance", never "CA approved".
  "0.001 percent need a CA" is a goal, not a measured fact; never state it as fact.
- Public repo: no Drive links or folder ids, no secrets, no host paths, no real data.
- Write code straight into files, do not print it in chat. After every unit: update this file, commit, rebuild zip.

## 1. Run (offline, python3 stdlib)
- python3 integration/run_all_tests.py      (about 40 s)
- python3 integration/scan_repo.py
- after editing rulepacks/ or integration/: run each rulepacks/*/make_manifest.py, then
  python3 integration/make_manifest.py integration, then python3 integration/engine/coverage_matrix.py --write
- mutation checks: check_mutations.py or run_mutations.py inside each pack (and integration/engine/)
- zip + bundle: sh contrib/RELAY/mkzip.sh OUTDIR CHECKPOINT   (commit first)

## 2. Work list
- [x] C1 merge dev-02/03/04/08 + relay/work (R7)
- [x] 1-8 scan fixes (named constants, scaleb, fy_start from params name, parse_float, not-money, NEEDS_VERIFICATION, scanner CONTRACT_POLICY + duplicate-fixture rule with test, LIABILITY sys.path)
- [x] 9-10 surcharge in scope: G25 = 1123210.00 (surcharge 7.00); manifests + coverage matrix regenerated
- [x] A rerun suite + mutation checks
- [ ] C integration/assurance/ (TOP PRIORITY): independent FY2025-26 calculator from law, official examples, random differential tests, routing AUTO_CLEARED / NEEDS_INFO / EXPERT_REVIEW / CA_REQUIRED_BY_LAW
- [ ] B income above 50 lakh never shown as ITR-1; wire ITRFORM_SELECT
- [ ] D wire CG, VDA, ESOP, PRES, TRADER, COMPLIANCE into the engine
- [ ] E scan of rulepacks on main: old findings incl. 3 DRIVE_REFERENCE (public repo)
- [ ] F keep zip + handoff current

## 3. Verified at this checkpoint
- run_all_tests 16/16 suites PASS. Engine mutants 26/26, coverage-matrix mutants 22/22.
- Pack mutants all killed except documented equivalents (LIABILITY C20, COMPLIANCE M03, SURCHARGE M02 + M08).

## 4. Known gaps / honest limits
- Nothing is pushed to GitHub until the founder pushes the bundle.
- Independent CA counts 0/30 and 0/12.

## 5. Push (founder, from a clone of the GitHub repo)
git fetch TAXDESK_RELAY_C2.bundle HEAD:relay/integrate-r8
git push origin relay/integrate-r8
Then open a pull request relay/integrate-r8 -> main (or merge after review).
