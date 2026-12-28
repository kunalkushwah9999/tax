# Load-Test Runbook (`ops/loadtest/RUNBOOK_LOADTEST.md`, WP C14)

> Status: `NOT_REPRESENTATIVE` until executed on target VM (`H-6`). Never make capacity claims from laptop/sandbox numbers.

```bash
python3 -I -B ops/loadtest/load_runner.py --help
python3 -I -B ops/loadtest/evaluate_triggers.py --input ops/loadtest/RESULTS_YYYYMMDD.json --target-hardware-note "OCI VM.Standard.A1.Flex 4 OCPU 24GB"
```

ADR-014 Stage B triggers:
- `SQLITE_BUSY` rate `> 0.5%`
- `lock_wait p95 > 100 ms`
- Sustained `p95 > 300 ms` for `>= 5 min`
