# DEV-03 - ICI_PEER_CHECK M1 - REPORT (slice S1, round r2)

r2 change: the lint pattern for Drive links no longer contains the literal host name (founder's grep rule). No other change; vectors, findings and results are identical to r1.

Status: DRAFT_UNAPPROVED. Claim flags (approved, filing_ready, ca_reviewed, production_ready): all false.
Nothing here is CA-reviewed. Synthetic numbers only.

## What was built
- `contrib/DEV-03/ICI_PEER_CHECK.md` - 17 findings (5 HIGH, 7 MEDIUM, 5 LOW), each a request for a later ICI version with a concrete vector.
- `contrib/DEV-03/ICI_PEER_CHECK/` - DESIGN.md, DECISIONS.md, GAPS.md, params.json (legal constants with 1961 + 2025 citations and reading levels), vectors.json (17 hand-derived vectors), check_peer_vectors.py (independent recomputation, lint, self-tests, mutation self-check), MANIFEST.sha256.
- No contract edit. Nothing under taxdesk/. PRES not touched.

## Basis and limits (read first)
The repo could not be read from the build sandbox: `git` has no network, and web fetch returned only a stale snapshot without `rulepacks/` or `team/`. So the check is against the ICI 0.1.0 / ADR-011 / ADR-012 FACTS in COMMON RULES. SPEC.md and examples V08/V09/I13 were not read, and the PRES zip was not attached. Every finding is CANDIDATE until HANDOFF step 1.

## Real test results (python3 -I, run in the build sandbox, Python 3.12.3, 2026-12-12)
- Vectors: 17 total; 15 recomputed by independent calculators and 75 reading fields matched; 2 structural (expected behaviour only).
- Negative self-tests: 12/12 caught (one-paisa change, one-decimal money, negative zero, leading zero, missing reading, JSON float, NaN, duplicate key, missing 2025 citation, forbidden phrase, PAN-like string, capacity verb).
- Mutation self-check of the checker: 15 planted, 15 killed, 0 survivors.
- Lint: no approval claims, no Drive links, no PAN/Aadhaar/e-mail/phone-like strings, no unmeasured capacity wording in any file of the zip.
- Clean-room rerun from the final zip: see the chat reply (numbers identical to the above).
- Not applicable to a report slice: property tests, REST/security tests (DECISIONS D-07).
- NOT_MEASURED: nothing about users, concurrency or latency is claimed.

## Top gaps (full list in GAPS.md)
1. HIGH - SPEC.md, V08/V09/I13 and the PRES zip not read: some requests may already be covered.
2. MED - key legal readings (s.115BAC(6), s.80, s.115BBH(2), s.115BBJ) are MEMORY_ONLY; all 2025-Act citations NEEDS_VERIFICATION.
3. MED - the checker proves arithmetic, not legal correctness; lead should hand-check V-PC-01, V-PC-04, V-PC-10.

## Assumptions SETOFF (S2) will code against
A1-A6 in ICI_PEER_CHECK.md (net excludes speculative; capital loss via `cg_loss_remaining`; s.80 warning; alternative_document; INPUT_REJECTED; assumed document shape).

## Decisions
D-01 to D-10 in ICI_PEER_CHECK/DECISIONS.md.

## Most important finding for the founder right now
PC-04 and PC-05: belated AY2026-27 returns are open until 31 Dec 2026. As we read the law (MEMORY_ONLY, to be verified), a belated filer may be unable to choose the old regime and may lose carry-forward of business and capital losses. The product must not show an "old regime saves Rs X" figure or promise a carry-forward for belated filers until a CA confirms.
