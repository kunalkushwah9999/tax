# Delivery verification — 5.5.0

25 November 2026. See the section "Release-site and delivery checks" in STARTUP_RELEASE_V5_5_0.md for the 5.5.0 results and
`final_delivery_checks.json` for the clean-extraction record. 5.5.0 supersedes 5.4.0 (18 November), 5.3.1 (15 November), 5.3.0
(11 November), 5.2.1 (10 November) and 5.2.0 (9 November). The sections below describe earlier deliveries and are kept for history.
The JAR was built on 20 November and not rebuilt; the delivery checks ran on the extracted package without compiling anything.

# Delivery verification — 5.4.0

19 November 2026. See the section "Release-site and delivery checks" in STARTUP_RELEASE_V5_4_0.md for the 5.4.0 results and
`final_delivery_checks.json` for the clean-extraction record. Superseded by 5.5.0.

# Delivery verification — 5.3.1

15 November 2026. See the section "Release-site and delivery checks" in STARTUP_RELEASE_V5_3_1.md for the 5.3.1 results. Superseded by 5.4.0.

# Delivery verification — 5.3.0

11 November 2026. See the section "Release-site and delivery checks" in STARTUP_RELEASE_V5_3.md for the 5.3.0 results. Superseded by 5.3.1.

# Delivery verification — 5.0.0

3 November 2026. Both ZIP manifests were verified. The current code/resource/JAR
payload was extracted into a separate directory and started with the packaged
launcher, without compilation or rebuilding. Bundled engineering preflight passed.

Observed against that extracted payload:

- Core API: 49/49 groups passed.
- Account-security API: 25 run, 24 passed, one intentional two-node-SQL-only skip.
- Private workbench API: 24/24 passed.
- Actual Java/Python native-worker API: 20/20 passed.
- TEST commerce/consent/expert/feedback/bundle API: 36/36 passed.
- A private capital ledger persisted across application restart unchanged.
- MFA remained enabled after restart, with consumed recovery codes still removed;
  two distinct recovery-code sign-ins changed the remaining count from 10 to 9
  and then 8 across the restart.
- Encrypted local backup creation and verification passed.
- The startup JAR remained byte-identical; no classes directory or rebuild was used.

Startup JAR SHA-256:
`1548c778417a554434b1ea467c6cea162787f398e75ca2d7742838391e841feb`.

After this smoke, current-release documentation clarified that 12 RFC checks use
six published time points at two digit widths; this verification document and
checksum manifests were also added/updated. Entry-by-entry comparison confirms
that tested code, resources, fixtures, executable and test-report bytes are unchanged.
Both final ZIPs carry the same file payload under their existing top-level names.

These are delivery/engineering checks, not statutory tax or production approval.
Independent tax approvals remain 0/30. Read STARTUP_RELEASE_V5.md and OWNER_HANDOFF.md
for implemented scope and remaining software/external work. Synthetic data only.
