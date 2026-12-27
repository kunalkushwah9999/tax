# Environment Audit Evidence Note (Phase 26 - DRAFT_UNAPPROVED)

**Audit Date:** 2026-12-24  
**Repository Branch:** `feat/blocker-closure-b1-b7` (tag `phase-26-cert-start` at `e907ef8`)  
**Environment Classification:** `LOCAL_DEVELOPER_WORKSTATION` (`NOT_REPRESENTATIVE` of production hardware)

## Host & Runtime Inventory

| Component | Exact Measured Version / Value |
| --- | --- |
| Operating System | `Linux kali 7.3.7+kali.3-amd64 #1 SMP PREEMPT_DYNAMIC Kali 7.3.7-1kali4 (2026-12-14) x86_64` |
| CPU / Memory | `12th Gen Intel(R) Core(TM) i5-1235U` (`12` logical CPUs), `19Gi` RAM (`14Gi` available) |
| Python | `Python 3.14.11` |
| Java (sealed `taxdesk/` 5.5.0) | `openjdk version "25.0.5.1" 2026-11-17` |
| C++ Compiler (`autoca/cpp_engine/`) | `g++ (Debian 16.2.0-5) 16.2.0` |
| SQL Database Binary | `mysqld Ver 11.8.9-MariaDB-4` (**MariaDB 11.8.9 — NOT Oracle MySQL 8.4**) |
| Embedded DB (`autoca/`) | Python SQLite WAL (`autoca/backend/store_v3.py`) |
| Chromium + WebDriver | `Chromium 156.0.8078.149` + `ChromeDriver 156.0.8078.149` |
| Firefox + WebDriver | `Mozilla Firefox 153.8.0esr` + `/usr/bin/geckodriver` |
| Missing / Unavailable Tools | `tesseract` (NOT installed), `node` (NOT installed), `playwright` (NOT installed), `WebKit/Safari` (NOT available) |
| CI Workflows (`.github/workflows/`) | **NONE PRESENT** (`NO_GITHUB_WORKFLOWS`) |
| Mobile / PWA Artifacts | **NONE PRESENT** (no `AndroidManifest.xml`, `build.gradle*`, `pubspec.yaml`, `capacitor.config*`, `manifest.json`, `manifest.webmanifest`, `sw.js`, `service-worker.js`) |

## Live Running Services (Loopback Only)

| Port | Service | HTTP Status | Key Log Confirmation |
| --- | --- | ---: | --- |
| `8788` | Sealed `taxdesk/` Java `5.5.0` | `200` | `STARTUP_URL=http://127.0.0.1:8788` (`Development release. Synthetic data only.`) |
| `8790` | Active Slice 1 (`integration/platform/` + `web/`) | `200` | `TAXDESK_SLICE1_LISTENING http://127.0.0.1:8790/` |
| `8795` | AutoCA (`autoca/run.py --port 8795`) | `200` | `AUTOCA_LISTENING http://127.0.0.1:8795/` (`avg_ipc_us=343`, `claims.approved: false`) |

## Environment Limitations

1. Local laptop benchmarks are `NOT_REPRESENTATIVE` of production multi-node TLS/KMS/managed-DB hardware.
2. No Oracle MySQL `8.4` server is installed; MariaDB `11.8.9` results do NOT establish Oracle MySQL `8` certification.
3. No AWS/GCP KMS, real SMTP/SMS/WhatsApp, payment gateway, GSTN/GSP, TRACES, or CBDT ERI credentials are configured.
4. No WebKit/Safari engine exists on Linux for cross-browser verification.
