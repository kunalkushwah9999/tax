# U4 Handoff - Local Pre-Push Gate (`DEV-11`)

Date: 2026-12-16   Branch: `neon/work`   Status: **DRAFT_UNAPPROVED**

## 1. How to Run Before Every Push

```cmd
integration\prepush.cmd
```

Useful flags:
- `--allow-dirty`: verify all non-clean checks before staging/committing.
- `--skip-tests`: quick static check of clean tree, seal, namespace, `14` manifests, and `scan_repo`.
- `--json`: machine-readable gate status output.

## 2. Next Task

- **`U5` — Known-Gap Burn-Down:** Review `contrib/DEV-11/SELF_AUDIT.md` and every `GAPS.md` under `integration/` and `rulepacks/ASSEMBLER_FY2526/`; fix H/M gaps inside `DEV-11` paths and write proposals under `contrib/DEV-11/PROPOSALS/` for external items.
