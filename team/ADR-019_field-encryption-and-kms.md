# ADR-019: Field Encryption, Key Custody & Cloud KMS Boundary (PROPOSED)

- **Status:** `PROPOSED` (human item `H-5` / `H-11` pending)
- **Honest Constraint:** Python stdlib has **no AES-GCM**. TaxDesk does **NOT** hand-roll AES or XOR ciphers.

| Layer | Status Today | Notes |
|---|---|---|
| Passwords | PBKDF2-HMAC-SHA256 salted | Implemented in `integration/platform/ids.py` & `autoca/backend/` |
| Blind index / integrity tags | Versioned HMAC-SHA256 (`app/security/key_provider.py`) | Key file outside repo, mode `0600`, rotatable |
| Disk / Volume encryption at rest | OS / Cloud volume responsibility | Required before real-data launch (`H-5`) |
| Field-level AES-GCM envelope encryption | `NOT_CONFIGURED` (`CLOUD_KMS_NOT_CONFIGURED`) | Requires approved pinned package exception (`ADR-014`) + AWS/GCP KMS (`H-5`) |
| Key backup separation | Manual procedure (`H-11`) | Never store key file in the same archive as SQLite/MySQL backup |
