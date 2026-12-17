# DEV-08 WEB_REVIEW M1 HANDOFF

How to run
```bash
cd web
python3 -I -B -m unittest discover -s tests -p 'test*.py'
node --test tests/*.test.mjs
python3 -I -B tests/check_mutations.py
python3 -I -B make_manifest.py --check
```

What changed
- Added `web/tools/check_web.py`, a strict stdlib static gate with self-injected rule fixtures.
- Added Node logic tests under `web/tests/*.test.mjs`; `web/package.json` only sets `type=module` and a test script, with no dependencies.
- Hardened API error mapping, money parsing, belated comparison rendering, dynamic labels, focus management, aria-live regions, autocomplete, focus contrast, and SC09 next-step copy.

How to extend
- New UI rule: add the check to `web/tools/check_web.py`, add a `RULE_FIXTURES` entry with one injected violation, and add a mutant in `web/tests/check_mutations.py` if the rule is security/accessibility critical.
- New user-visible string: add `en.json` and `hi.json` keys together; keep `hi.json` status `DRAFT_TRANSLATION` until human review.
- New money field: route it through `normalizeMoneyInput`, keep JSON as two-decimal strings, never use float conversions.

Known traps
- The prompt's repo note says DEDVIA baseline 211, but current GitHub `neon/work` HEAD measures 235; do not "fix" the repo to match the prompt.
- Whole-repo baseline already had `integration/platform` and `ops/tests` failures from `WORKER_TIMEOUT`; Z1 did not touch the server/engine.
- The prompt assigns DEV-08 the `web/**` namespace, but trusted `qa/namespaces.json` is still on the older pack assignment; update that trusted config or the mechanical gate will keep reporting `NS_OUTSIDE` for web files.
- `run_checks()` alone is not enough for checker trust; `validate_web_static()` must keep running the injected fixtures.

Top three review points
1. Confirm the belated BOTH-run suppression in `web/src/render.js` is the intended product behaviour for R16.
2. Review the safe API error mapping in `web/src/api.js`; raw server detail is retained on `err.problem` for debugging but not rendered.
3. Review whether the static checker rules are too strict or too weak for the Team Lead gate, especially label association and storage/console bans.
