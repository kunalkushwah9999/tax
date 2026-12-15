# S6 Handoff - Vanilla ES Module Web UI (`web/`, `DEV-11`)

## How to Launch Full Stack Locally

`python -I -B integration/platform/server.py --host 127.0.0.1 --port 8790`
Open `http://127.0.0.1:8790/` in browser (`SC01`, `SC02`, `SC03`, `SC04`, `SC05`, `SC06`, `SC08`, `SC09` + EN/HI switcher).

## Next Milestone

Start `S7`: add `docs/privacy/` DPDP drafts (`8y` default / `10y` alternative retention, purpose-bound consent, breach procedure, grievance placeholder), `ops/` VM/Nginx/systemd/backup-restore/loadtest (`NOT_REPRESENTATIVE`, `UNTESTED_ON_TARGET`), `integration/contract_tests/` verifying real `ICI_0_1` examples across `DEDVIA`, `SETOFF`, `LIABILITY`, and `ASSEMBLER`, plus `DEV-09` CI/gate proposals staged safely inside `contrib/DEV-11/PROPOSALS/`.
