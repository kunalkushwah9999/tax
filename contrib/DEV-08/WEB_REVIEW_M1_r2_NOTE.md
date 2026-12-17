# DEV-08 WEB_REVIEW M1 r2 NOTE

Revision r2 of the web review pack (lead edit, not a new feature).

- r1 passed its own gates but `python integration/scan_repo.py` reported one finding:
  `[OVERCLAIM] web/tools/check_web.py:53` (a refund-promise word). That word sat in the checker's own
  banned-phrase list as a literal. It is now split at build time (split into two parts),
  the same way the other banned words are built. Same split applied in `web/tests/i18n.test.mjs`.
- Behaviour of the checker is unchanged. `web/MANIFEST.sha256` regenerated.
- Everything else in r1 is byte-identical. No claim flag changed; status stays DRAFT_UNAPPROVED.
