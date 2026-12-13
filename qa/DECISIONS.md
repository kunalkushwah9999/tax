# DEV-09 decisions

| Id | Decision | Why |
|---|---|---|
| D-01 | Zips are `DEV-09_QA_S<n>_r1.zip` and cumulative: apply only the newest one | One `qa/MANIFEST.sha256` has to cover the whole namespace |
| D-02 | Our manifest line is `<sha256> <size> <repo path>`; the verifier also accepts the ICI form `<sha256> <path>` (pack-relative) | The brief asks for size; the ICI template has none |
| D-03 | Severities S1-S4; S1 -> REJECT, S2/S3 -> ACCEPT_WITH_FIXES | One model for the tool, the plan and defect notes |
| D-04 | Gate the zip BEFORE it is unzipped into the public repo; CI is the second line | A pushed secret cannot be un-leaked |
| D-05 | Repo HEAD 012dad8 is newer than the brief's 21635dd; current repo is used. Extra small files read: team/README.md, INTEGRATION_LOG.md, .gitattributes, .gitignore | Namespaces and line-ending policy are only there |
| D-06 | Drive instructions still in README/HANDOFF/team docs are treated as outdated (brief: Drive no longer used) | Latest instruction wins |
| D-07 | Delivered tests run as `python3 -I -B -m unittest discover -s <folder> -p 'test*.py'`, not `python3 -I test_pack.py` | The latter fails for ICI_0_1 (plain import under -I). See defects/FOR_TEAM_LEAD L-4 |
| D-08 | Root `MANIFEST.sha256` / `REPORT.md` (pre-GitHub zips) are S3 `LEGACY_ENVELOPE`, never copied; every other file outside the namespace is S1 | Six real zips use that format; rejecting all would hide their real results |
| D-09 | `namespaces.json` and `waivers.json` are read only from the folder of the running tool; a delivery that changes them gets S3 `CONFIG_CHANGED` | A developer must not waive their own defects |
| D-10 | Safety, claim-flag, manifest-hash, sealed-tree and test-failure findings can never be waived | Rule 1 of the COMMON RULES |
| D-11 | Waivers shipped now are PROPOSED (4 lines, labelled) until the Team Lead confirms | Rule 1: no approval is invented |
| D-12 | Reports never contain a matched secret or personal value (masked), and test output is redacted | Reports are pasted into public logs |
| D-13 | Reading levels beyond the five in the COMMON RULES stay S2 until the lead decides (OFFICIAL_SUMMARY_READ is used by 4 packs) | The brief is the latest instruction |
| D-14 | A crash inside the tool exits 3 and prints no verdict | Exit 1 would look like ACCEPT_WITH_FIXES |
