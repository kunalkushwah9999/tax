# TaxDesk Offline Stdlib Load Test Kit (`ops/loadtest/`)

**Status: NOT_REPRESENTATIVE (DEV-10 synthetic benchmark tool, stdlib only).**

Measures single-host loopback HTTP latency/throughput across 4 core scenarios (`anonymous_compute`, `register_login`, `return_compute`, `returns_list`) using Python stdlib (`http.client`, `concurrent.futures`). Outputs include mandatory honest metadata (`measured_on`, `hardware`, `tool`, `status: "NOT_REPRESENTATIVE"`) and never assert production capacity targets.
