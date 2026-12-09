# ADR-011 — Where the law is silent: declared default, visible alternative, CA question

Date: 2026-12-08 (IST). Status: ACCEPTED by the Team Lead (proposed after DEV-02's Day-0 report). Applies to every rule pack and to the ICI.

## Context
Some computations depend on an ordering or interpretation the statute does not fix (example: the order in which a capital loss is set off across buckets with different rates). A silent default hides a tax difference; blocking every such case makes the pack useless to a CA.

## Decision
1. The ordering or interpretation is an explicit RULE in `rules.json` (status `NEEDS_VERIFICATION`), and its choice is a PARAMETER (for example an ordered list), never hard-wired in code.
2. The default is, in this order: (a) what the official utility or its instructions do, if that is cited from a source; (b) otherwise the assessee-favourable choice, stated as such.
3. If another admissible choice would change the amount of tax, the result carries warning code `ORDER_DEPENDENT` and `workings.alternative_total` (informational, never used downstream). If the alternatives cannot be computed from the input, return `SCOPE_BLOCKED`.
4. `OPEN_QUESTIONS.md` states the question for the CA with both numbers from a concrete vector. At least four vectors per pack exercise this behaviour wherever such a rule exists.
5. Status stays `CALCULATED_UNAPPROVED`; no claim flag changes.

## Consequences
The CA sees the choice, its effect and the source in one place. The Java port reads the same parameter. Reviewers check that no ordering is hard-coded.
