# DEV-09 QA / performance / CI - design (STEP 1)

## Who is hurt today
- **Founder-ops (main user):** nine free-account developers produce zips of uneven quality; one person cannot review them. The repo is public, so a secret or real PAN pushed once is leaked for good.
- **Taxpayer:** a wrong or silently changed rule reaches them as a wrong amount, a notice or a delayed refund.
- **CA:** cannot trust workings if "tests pass" or "reviewed" may be invented.
- Seen on 2026-12-11: the repo (HEAD 012dad8) already has six developer zips committed unreviewed in `incoming-zips/`, two of them byte-identical.

## How others handle it
Internal QA of ClearTax, Tax2win, Quicko, TaxBuddy and myITreturn is not public (NEEDS_VERIFICATION); users see only results (public complaints: refund delays, support, late fees - SECONDARY, brief). CA desktop tools (Winman, CompuTax) ship vendor-tested updates the CA must trust (MEMORY_ONLY). The government portal validates uploads against published ITR schemas and validation rules (MEMORY_ONLY): a mechanical gate everyone passes, which is the idea copied here.

## Options for the delivery gate
| Option | Advantages | Disadvantages | Fix for the disadvantage |
|---|---|---|---|
| A. Team Lead chat reviews by hand | Judgement, no code | Different checks each time; limits run out; can be talked into "looks fine" | Keep the Lead for design review; automate every mechanical check |
| B. GitHub Actions only (after push) | Free on public repos; nobody can forget it | Too late for secrets/PII; unsafe zip already unpacked on the founder's machine | Needs a pre-push gate as well |
| C. Local gate on the **zip before unzipping** + CI as second line | Stops leaks and zip-slip before they touch the repo; same code in both places | Founder must remember one command; heuristics give false positives; runs delivered code | One command; every finding prints its reason; waivers only from the trusted repo copy; scrubbed environment and timeouts; `--no-exec` |

**Chosen: C.** It is the only option that protects the public repo before the push.

## Design rules of the gate
1. Static safety first; code from an unsafe archive is never executed.
2. Trusted config (`namespaces.json`, `waivers.json`) is read next to the running tool, never from the delivery.
3. Never ACCEPT without having run the tests.
4. Findings use one severity model (TEST_PLAN.md): S1 -> REJECT; S2/S3 -> ACCEPT_WITH_FIXES; S4 -> note.
5. Safety, claim-flag and sealed-baseline findings cannot be waived.
6. ACCEPT is an engineering gate. It is not CA approval and flips no claim flag.

## Out of scope
Legal correctness of tax rules (L10, CA only). A security sandbox against a determined attacker (stdlib cannot block network or file reads; run unknown zips in CI or a throw-away VM). Load numbers for a backend that does not exist yet. UI testing.

## Problem -> feature -> test id (ids are in `tests/vectors.json`)
| Problem | Feature / rule | Test id |
|---|---|---|
| Zip writes outside the repo | path, symlink, case and Windows-name checks | V02-V05, V14 |
| Zip bomb / nested zip / hidden bytecode | streamed size limit, magic bytes, `.pyc` ban | V06-V09, V12 |
| Developer edits sealed or foreign files | `namespaces.json`, taxdesk guard, tree seal | V14-V17, R02 |
| Files swapped after hashing | manifest checked both ways | V18-V21 |
| Faked approval or overclaim | claim flags, status vocabulary, wording | V22, V23, V43, V44 |
| Leak into a public repo | secrets, PAN, Aadhaar (Verhoeff), e-mail, Drive links | V24-V31 |
| Float money / legal numbers in code | JSON and Python AST checks | V34-V36 |
| "Tests pass" without proof | clean-copy rerun, mutation recount | V37-V39, V46 |
| Developer waives own defects | trusted-config rule, non-waivable list | V47-V49 |
| Delivered test steals CI secrets | scrubbed environment, process-tree kill | V50 |
