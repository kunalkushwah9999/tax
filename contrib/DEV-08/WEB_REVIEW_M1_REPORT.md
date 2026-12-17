# DEV-08 WEB_REVIEW M1 REPORT

1. **Verdict:** DRAFT_UNAPPROVED, ready for Team Lead engineering review. This is not a CA sign-off and flips no claim flag.

2. **What was built**
- `web/tools/check_web.py`: stdlib static gate for CSP, sinks, URL handling, storage, console logging, labels, buttons, anchors, aria-live status regions, money-string rules, i18n parity, privacy literals, package module type, and injected rule fixtures.
- `web/tests/test_web.py`: runs static checks plus rule fixtures, same-origin HTTP asset checks, and optional Node logic tests.
- `web/tests/*.test.mjs` and `web/package.json`: Node logic tests for format, payload, i18n, and API error mapping.
- `web/tests/check_mutations.py`: expanded mutation set to 44 product/checker mutants.
- `web/src/api.js`: safe API Problem mapping and defensive JSON parsing.
- `web/src/format.js`: strict string-only money normalization with Indian grouping validation.
- `web/src/payload.js`: stricter money error text and broader belated phrase guard.
- `web/src/render.js`: belated comparison suppression and SC09 next-step guidance.
- `web/src/main.js`, `web/index.html`, `web/styles/main.css`, `web/messages/{en,hi}.json`: accessibility, focus, aria-live, autocomplete, contrast, Hindi draft scope-next strings.
- `web/SPEC.md`, `web/GAPS.md`, `web/MANIFEST.sha256`: updated.
- `contrib/DEV-08/WEB_REVIEW.md`: 36-finding static review.
- `contrib/DEV-08/WEB_REVIEW_M1_REPORT.md`, `contrib/DEV-08/WEB_REVIEW_M1_HANDOFF.md`, `contrib/DEV-08/MANIFEST.sha256`: review pack and manifest.

3. **Baseline and final numbers**
- Repo source used: GitHub `neon/work`, committed HEAD short id `66765e5` (newer than the prompt's `8af498c` note; full hash intentionally not embedded in this report).
- Python: `Python 3.12.12`.
- Baseline measured before changes: ICI_0_1 `Ran 51 tests ... OK`; DEDVIA_FY2526 `Ran 235 tests ... OK`; whole repo `SUMMARY: 14/16 suites PASSED; failed=['integration/platform', 'ops/tests']` due `WORKER_TIMEOUT`; web tests `Ran 2 tests ... OK`; web mutants `mutants planted: 22, killed: 22`; web manifest `manifest OK: 15 file(s)`.
- Prompt expected DEDVIA baseline `211`, but current `neon/work` measures `235`; this report records the measured number, not the remembered one.
- Namespace conflict: this DEV-08 prompt assigns `web/**` and `contrib/DEV-08/**`, but the repo's trusted `qa/namespaces.json` still lists older DEV-08 pack namespaces. The current mechanical gate therefore reports `NS_OUTSIDE` for `web/` files until the Team Lead updates that trusted config; the engineering checks themselves pass when the gate runs with the prompt-correct DEV-08 namespace (`web/`, `contrib/DEV-08/`). Per the prompt, the prompt wins and this conflict is recorded here.
- Final after changes: web tests `Ran 3 tests ... OK`; Node logic `15 pass, 0 fail`; web mutants `mutants planted: 44, killed: 44`; web manifest `manifest OK: 21 file(s)`; contrib manifest `manifest OK: 3 file(s)`; static checker issues `0`; injected rule fixture failures `0`; hygiene scan problems `0`.

4. **Commands run and real output, trimmed**
```text
$ python3 --version
Python 3.12.12

$ python3 -I -B -m unittest discover -s rulepacks/_contracts/ICI_0_1 -p 'test*.py'
Ran 51 tests in 0.963s
OK

$ python3 -I -B -m unittest discover -s rulepacks/DEDVIA_FY2526 -p 'test*.py'
Ran 235 tests in 2.858s
OK

$ python3 -I -B integration/run_all_tests.py
SUMMARY: 14/16 suites PASSED; failed=['integration/platform', 'ops/tests']

$ python3 -I -B -m unittest discover -s web/tests -p 'test*.py'
Ran 3 tests in 1.567s
OK

$ node --test web/tests/*.test.mjs
# tests 15
# pass 15
# fail 0

$ python3 -I -B web/tests/check_mutations.py
mutants planted: 44, killed: 44

$ python3 -I -B web/make_manifest.py --check
manifest OK: 21 file(s)
```

5. **Hand-derived vector table**
- W-01 format normalize accepts `12,34,567.00`, blanks, integers, huge 13-digit value.
- W-02 format normalize rejects `1.0`, `1.000`, `01.00`, `-0.00`, `+5.00`, `1e3`, `NaN`, `Infinity`, Western `1,000.00`, Unicode digits, 14-digit overflow, arrays, objects, booleans.
- W-03 formatInr groups `1234567.00` as `Rs 12,34,567.00`, `10000000.00` as `Rs 1,00,00,000.00`, negatives with `-Rs`, and 13-digit huge values.
- W-04 sumMoneyStrings carries `1.23 + 2.77 = 4.00` without float drift.
- W-05 buildQuickCalcPayload emits period FY 2025-26 / AY 2026-27 and exact two-decimal strings.
- W-06 blank taxes paid remain `UNKNOWN` and `credits.tds` remains `null`, not guessed zero.
- W-07 payload rejects hostile money and bad DOB.
- W-08 belated sanitizer blocks `saves`, `recommended`, and similar advice phrases.
- W-09 extractAssemblerSummary picks `ASSEMBLER_FY2526` and forwards workings, warnings, and scope blocks.
- W-10 EN/HI message key sets are identical and `hi.json` stays `DRAFT_TRANSLATION`.
- W-11 translation strings are non-empty and carry no overclaim wording.
- W-12 API success uses same-origin credentials and Idempotency-Key shape.
- W-13 API problem mapping preserves safe code but replaces raw detail with a generic status message.
- W-14 malformed JSON success maps to `API_BAD_RESPONSE` and unsafe problem codes map to `API_ERROR`.
- W-15 rule fixtures inject one violation per checker rule and require detection.

6. **Parameter table**
- No tax-law parameter was added, edited, or interpreted in this UI unit. Every legal number still comes from the existing engine/pack parameter files outside DEV-08 namespace. Reading level: not applicable for Z1.

7. **Gap list with severity**
- Same as `web/GAPS.md`: H translation/legal review pending; H unapproved calculations; M real browser E2E pending; M full wizard bilingual surface; M print/deep-zoom audit pending; L offline document byte upload; L firm staff/client bulk CSV UI; L contrast coverage is rule-based.

8. **Open legal questions for a CA**
- No new legal reading was introduced. Existing CA questions remain: independent review of all outputs, belated-return regime-choice effects for AY 2026-27, and human review of Hindi statutory terminology.

9. **What I did NOT do**
- Did not change `integration/platform`, the engine, rule packs, tax numbers, API routes, or server code.
- Did not run or claim real-browser SC01..SC09 tests; that is Z3.
- Did not add payment integration, filing, document upload, print stylesheet, or a full dynamic Hindi translation pass.
- Did not use any network resource, CDN, framework, or third-party test dependency.
- Did not mark any result as reviewed, filing-ready, or claim any claim flag as true.

10. **Self-check output**
- Static checker: `run_checks issues: []`; `fixture failures: []`.
- Hygiene scan over `web/` and `contrib/DEV-08/`: `scan problems: 0`; documented non-ASCII remains only in `web/messages/hi.json` because it contains Hindi UI text.
- Fresh-copy commands to run after unzip:
```text
python3 -I -B -m unittest discover -s web/tests -p 'test*.py'
node --test web/tests/*.test.mjs
python3 -I -B web/tests/check_mutations.py
python3 -I -B web/make_manifest.py --check
python3 -m zipfile -l DEV-08_WEB_REVIEW_M1_r1.zip
```
- Delivery gate with the prompt-correct DEV-08 namespace (`web/`, `contrib/DEV-08/`): `VERDICT: ACCEPT`; `Blocker S1: 0 | Major S2: 0 | Minor S3: 0`; `Tests: 3 chale, 0 folder fail | Mutations: 44/44 killed`.
- Delivery gate with the repo's current trusted `qa/namespaces.json`: still `NS_OUTSIDE` for `web/` because that trusted file predates this prompt's DEV-08 web assignment; engineering checks are green once the trusted config matches the prompt.
- Final source-tree verification output is shown in section 4.
