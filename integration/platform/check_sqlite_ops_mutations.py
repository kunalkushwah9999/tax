"""Semantic mutation suite for integration/platform/sqlite_ops.py and backup.py (T4)."""
from __future__ import annotations

import base64
import hashlib
from pathlib import Path
import sqlite3
import sys
import tempfile
import types

PLATFORM_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLATFORM_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

MUTATIONS = [
    ("sqlite_ops.py", "01_skip_wal_busy_fail", 'if require_full and (busy != 0 or ckpt_frames < log_frames):', 'if False:'),
    ("sqlite_ops.py", "02_skip_audit_count_check", 'if len(rows) != expected_seq_max:', 'if False:'),
    ("sqlite_ops.py", "03_skip_audit_seq_gap", 'if int(r["seq"]) != idx:', 'if False:'),
    ("sqlite_ops.py", "04_skip_audit_prev_hash", 'if str(r["prev_hash"]) != prev_hash:', 'if False:'),
    ("sqlite_ops.py", "05_skip_audit_hash", 'if calc != str(r["hash"]):', 'if False:'),
    ("sqlite_ops.py", "06_skip_audit_head", 'if prev_hash != expected_head:', 'if False:'),
    ("sqlite_ops.py", "07_skip_backup_sha_verify", 'if expected_sha256 is not None and not hmac.compare_digest(actual_sha, expected_sha256.lower()):', 'if False:'),
    ("sqlite_ops.py", "08_skip_integrity_check", 'if ic_rows != ["ok"]:', 'if False:'),
    ("sqlite_ops.py", "09_skip_fk_check", 'if fk_rows:', 'if False:'),
    ("sqlite_ops.py", "10_allow_bak_overwrite", 'if dst_db.exists() and not overwrite:', 'if False:'),
    ("sqlite_ops.py", "11_skip_pre_restore_verify", 'pre_check = verify_backup(backup_db, expected_sha256=expected_sha256)', 'pre_check = {"sha256": file_sha256(backup_db)}'),
    ("sqlite_ops.py", "12_allow_non_increasing_mig", 'if m.version <= prev:', 'if False:'),
    ("sqlite_ops.py", "13_skip_missing_applied_mig", 'if expected is None:', 'if False:'),
    ("sqlite_ops.py", "14_skip_mig_name_check", 'if str(r["name"]) != expected.name:', 'if False:'),
    ("sqlite_ops.py", "15_skip_mig_checksum_check", 'if not hmac.compare_digest(str(r["checksum"]), expected.checksum):', 'if False:'),
    ("sqlite_ops.py", "16_allow_shredded_key_write", 'if str(row["state"]) != "ACTIVE":', 'if False:'),
    ("sqlite_ops.py", "17_skip_shred_state_check", 'if krow is None or str(krow["state"]) != "ACTIVE":', 'if False:'),
    ("sqlite_ops.py", "18_skip_aad_binding", 'if str(row["aad"]) != expected_aad:', 'if False:'),
    ("sqlite_ops.py", "19_skip_mac_tag_verify", 'if not hmac.compare_digest(calc_tag, tag):', 'if False:'),
    ("sqlite_ops.py", "20_keep_dek_unwiped", 'shred_sentinel = "SHREDDED_" + ("0" * 35)', 'shred_sentinel = str(krow["key_b64"]) if krow else "SHREDDED"'),
    ("sqlite_ops.py", "21_skip_vacuum_after_shred", 'if vacuum:\n            conn.execute("VACUUM")', 'if False:\n            conn.execute("VACUUM")'),
    ("backup.py", "22_cli_zero_exit_on_error", 'return 2', 'return 0'),
]


def _run_with_mutated(target_file: str, mut_src: str) -> None:
    pkg = "integration.platform"
    orig_ops = sys.modules.get(f"{pkg}.sqlite_ops")
    orig_bak = sys.modules.get(f"{pkg}.backup")

    def load_mod(name: str, override: str | None = None):
        full = f"{pkg}.{name}"
        fp = PLATFORM_DIR / f"{name}.py"
        src = fp.read_text(encoding="utf-8") if override is None else override
        mod = types.ModuleType(full)
        mod.__file__ = str(fp)
        mod.__package__ = pkg
        sys.modules[full] = mod
        exec(compile(src, str(fp), "exec"), mod.__dict__)
        return mod

    try:
        ops = load_mod("sqlite_ops", mut_src if target_file == "sqlite_ops.py" else None)
        bak_mod = load_mod("backup", mut_src if target_file == "backup.py" else None)
        from integration.platform.store import TaxDeskStore

        with tempfile.TemporaryDirectory(prefix="td_mut_t4_") as td:
            root = Path(td)
            db = root / "m.db"
            st = TaxDeskStore(str(db), pbkdf2_iterations=50)
            cred = "MutSql#" + str(12345678)
            r1 = st.register(email="m1@example.invalid", password=cred, display_name="M1", accepts_notice_version="v1", request_id="req_m1", ip="127.0.0.1")
            r2 = st.register(email="m2@example.invalid", password=cred, display_name="M2", accepts_notice_version="v1", request_id="req_m2", ip="127.0.0.1")
            t1, t2 = r1["tenant"]["id"], r2["tenant"]["id"]
            st.close()

            # 01: busy checkpoint fail
            # Simulate open write lock in conn_lock for WAL busy check, OR pass require_full with locked DB
            bak1 = root / "b1.db"
            info = ops.online_backup(db, bak1)
            try:
                ops.online_backup(db, bak1, overwrite=False)
                raise AssertionError("10_allow_bak_overwrite survived")
            except ops.SQLiteOpsError:
                pass

            # Check WAL busy (01): hold concurrent uncommitted WAL write so wal_checkpoint returns busy=1
            c_lck = sqlite3.connect(str(db), isolation_level=None)
            try:
                c_lck.execute("PRAGMA journal_mode=WAL")
                c_lck.execute("BEGIN IMMEDIATE")
                c_lck.execute("UPDATE tenants SET display_name = 'LockedWAL' WHERE id = ?", (t1,))
                try:
                    ops.wal_checkpoint_truncate(db, busy_timeout_ms=10)
                    raise AssertionError("01_skip_wal_busy_fail survived")
                except ops.SQLiteOpsError:
                    pass
                c_lck.execute("ROLLBACK")
            finally:
                c_lck.close()

            # 07, 11: wrong sha256 verify + restore refusal
            rest_fail = root / "rf.db"
            try:
                ops.verify_backup(bak1, expected_sha256="0" * 64)
                raise AssertionError("07 survived")
            except ops.SQLiteOpsError:
                pass
            try:
                ops.verified_restore(bak1, rest_fail, expected_sha256="0" * 64)
                raise AssertionError("11 survived")
            except ops.SQLiteOpsError:
                pass

            # 08: real integrity_check error ('non-unique entry in index ix') without sqlite3.DatabaseError
            bad_ic = root / "bad_ic.db"
            c_ic = sqlite3.connect(str(bad_ic), isolation_level=None)
            c_ic.execute("CREATE TABLE t(a INT)")
            c_ic.execute("INSERT INTO t VALUES(1),(2)")
            c_ic.execute("CREATE INDEX ix ON t(a)")
            c_ic.execute("INSERT INTO t VALUES(1)")
            c_ic.execute("PRAGMA writable_schema=ON")
            c_ic.execute("UPDATE sqlite_master SET sql = replace(sql, 'INDEX', 'UNIQUE INDEX') WHERE name = 'ix'")
            c_ic.close()
            try:
                ops.verify_backup(bad_ic)
                raise AssertionError("08 survived")
            except ops.SQLiteOpsError:
                pass

            # 09: FK check violation
            fk_f = root / "fk.db"
            ops.online_backup(db, fk_f)
            cf = sqlite3.connect(str(fk_f), isolation_level=None)
            cf.execute("PRAGMA foreign_keys=OFF")
            cf.execute("INSERT INTO memberships (tenant_id, user_id, role, status, version, created_at, updated_at) VALUES ('ten_MISSING', 'usr_MISSING', 'INDIVIDUAL', 'ACTIVE', 1, 'x', 'x')")
            cf.close()
            try:
                ops.verify_backup(fk_f)
                raise AssertionError("09 survived")
            except ops.SQLiteOpsError:
                pass

            # 02..06: audit tampering (03 recomputes valid hash at seq=2 so ONLY seq-gap check detects it)
            af_gap = root / "aud_03_gap.db"
            ops.online_backup(bak1, af_gap)
            cg = sqlite3.connect(str(af_gap), isolation_level=None)
            cg.row_factory = sqlite3.Row
            cg.execute("DELETE FROM audit_events WHERE tenant_id = ? AND seq > 1", (t1,))
            r1_row = cg.execute("SELECT * FROM audit_events WHERE tenant_id = ? AND seq = 1", (t1,)).fetchone()
            h_gap = hashlib.sha256(
                f"{r1_row['tenant_id']}|2|{r1_row['ts']}|{r1_row['actor_user_id'] or ''}|{r1_row['actor_role']}|"
                f"{r1_row['action']}|{r1_row['resource_type']}|{r1_row['resource_id'] or ''}|{r1_row['outcome']}|"
                f"{r1_row['request_id']}|{r1_row['detail_json']}|{r1_row['prev_hash']}".encode("utf-8")
            ).hexdigest()
            cg.execute("UPDATE audit_events SET seq = 2, hash = ? WHERE tenant_id = ? AND seq = 1", (h_gap, t1))
            cg.execute("UPDATE tenants SET audit_seq = 1, audit_head = ? WHERE id = ?", (h_gap, t1))
            cg.close()
            try:
                ops.verify_backup(af_gap)
                raise AssertionError("03 survived")
            except ops.SQLiteOpsError:
                pass

            for tag, sql, params in (
                ("02", "UPDATE tenants SET audit_seq = 99 WHERE id = ?", (t1,)),
                ("04", "UPDATE audit_events SET prev_hash = ? WHERE tenant_id = ? AND seq = 1", ("f" * 64, t1)),
                ("05", "UPDATE audit_events SET action = 'evil' WHERE tenant_id = ? AND seq = 1", (t1,)),
                ("06", "UPDATE tenants SET audit_head = ? WHERE id = ?", ("e" * 64, t2)),
            ):
                af = root / f"aud_{tag}.db"
                ops.online_backup(bak1, af)
                ca = sqlite3.connect(str(af), isolation_level=None)
                ca.execute(sql, params)
                ca.close()
                try:
                    ops.verify_backup(af)
                    raise AssertionError(f"{tag} survived")
                except ops.SQLiteOpsError:
                    pass

            # 12: non-increasing migration versions on clean DB
            c_fresh = sqlite3.connect(":memory:", isolation_level=None)
            try:
                try:
                    ops.apply_migrations(c_fresh, (ops.Migration(2, "m2", "SELECT 1;"), ops.Migration(1, "m1", "SELECT 1;")))
                    raise AssertionError("12 survived")
                except ops.MigrationError:
                    pass
            finally:
                c_fresh.close()

            # 13..15: migrations on populated DB
            ops.migrate_db(db, ops.DEFAULT_MIGRATIONS)
            cm = sqlite3.connect(str(db), isolation_level=None)
            cm.row_factory = sqlite3.Row
            try:
                try:
                    ops.apply_migrations(cm, (ops.DEFAULT_MIGRATIONS[0], ops.DEFAULT_MIGRATIONS[2]))
                    raise AssertionError("13 survived")
                except ops.MigrationError:
                    pass
                try:
                    ops.apply_migrations(cm, (ops.DEFAULT_MIGRATIONS[0], ops.Migration(2, "bad_name", ops.DEFAULT_MIGRATIONS[1].sql), ops.DEFAULT_MIGRATIONS[2]))
                    raise AssertionError("14 survived")
                except ops.MigrationError:
                    pass
                try:
                    ops.apply_migrations(cm, (ops.DEFAULT_MIGRATIONS[0], ops.Migration(2, ops.DEFAULT_MIGRATIONS[1].name, ops.DEFAULT_MIGRATIONS[1].sql + ";"), ops.DEFAULT_MIGRATIONS[2]))
                    raise AssertionError("15 survived")
                except ops.MigrationError:
                    pass

                # 16..21: crypto-shredding
                sec_a = b"MUT_SHRED_SECRET_PAYLOAD_A_0001"
                ops.put_encrypted_blob(cm, tenant_id=t1, blob_id="b1", plaintext=sec_a)
                ops.put_encrypted_blob(cm, tenant_id=t2, blob_id="b1", plaintext=b"MUT_SHRED_SECRET_B")
                # 18: AAD mismatch
                cm.execute("UPDATE encrypted_blobs SET aad = 'tampered' WHERE tenant_id = ? AND blob_id = 'b1'", (t2,))
                try:
                    ops.get_encrypted_blob(cm, tenant_id=t2, blob_id="b1")
                    raise AssertionError("18 survived")
                except ops.SQLiteOpsError:
                    pass
                cm.execute("UPDATE encrypted_blobs SET aad = ? WHERE tenant_id = ? AND blob_id = 'b1'", (f"{t2}|b1", t2))
                # 19: MAC tag tamper
                row_tag = cm.execute("SELECT tag_b64 FROM encrypted_blobs WHERE tenant_id = ? AND blob_id = 'b1'", (t2,)).fetchone()["tag_b64"]
                cm.execute("UPDATE encrypted_blobs SET tag_b64 = ? WHERE tenant_id = ? AND blob_id = 'b1'", (base64.b64encode(b"\x00" * 32).decode("ascii"), t2))
                try:
                    ops.get_encrypted_blob(cm, tenant_id=t2, blob_id="b1")
                    raise AssertionError("19 survived")
                except ops.SQLiteOpsError:
                    pass
                cm.execute("UPDATE encrypted_blobs SET tag_b64 = ? WHERE tenant_id = ? AND blob_id = 'b1'", (row_tag, t2))
                dek_a = cm.execute("SELECT key_b64 FROM tenant_keys WHERE tenant_id = ?", (t1,)).fetchone()["key_b64"].encode("ascii")
                cm.execute("CREATE TABLE IF NOT EXISTS _vac_probe (payload BLOB)")
                cm.execute("INSERT INTO _vac_probe (payload) VALUES (?)", (b"Z" * 131072,))
                cm.execute("CREATE TABLE IF NOT EXISTS _vac_anchor (payload BLOB)")
                cm.execute("INSERT INTO _vac_anchor (payload) VALUES (?)", (b"A" * 4096,))
                cm.execute("DROP TABLE _vac_probe")
                assert int(cm.execute("PRAGMA freelist_count").fetchone()[0]) > 0, "freelist setup failed"
            finally:
                cm.close()

            ops.shred_tenant_keys(db, tenant_id=t1, vacuum=True)
            disk_bytes = db.read_bytes()
            assert dek_a not in disk_bytes, "20/21 survived: raw DEK still present in DB bytes"
            cm2 = sqlite3.connect(str(db), isolation_level=None)
            cm2.row_factory = sqlite3.Row
            try:
                assert int(cm2.execute("PRAGMA freelist_count").fetchone()[0]) == 0, "21 survived: VACUUM did not clear freelist pages"
                try:
                    ops.get_encrypted_blob(cm2, tenant_id=t1, blob_id="b1")
                    raise AssertionError("17 survived")
                except ops.CryptoShreddedError:
                    pass
                try:
                    ops.put_encrypted_blob(cm2, tenant_id=t1, blob_id="b2", plaintext=b"new")
                    raise AssertionError("16 survived")
                except ops.CryptoShreddedError:
                    pass
            finally:
                cm2.close()

            # 22: CLI error exit non-zero
            rc = bak_mod.main(["verify", "--db", str(bak1), "--expected-sha256", "0" * 64])
            assert rc != 0, "22 survived"
    finally:
        if orig_ops is not None:
            sys.modules[f"{pkg}.sqlite_ops"] = orig_ops
        if orig_bak is not None:
            sys.modules[f"{pkg}.backup"] = orig_bak


def main() -> int:
    sources = {f: (PLATFORM_DIR / f).read_text(encoding="utf-8") for f in ("sqlite_ops.py", "backup.py")}
    planted = len(MUTATIONS)
    killed = 0
    survived: list[str] = []
    for fname, mname, old, new in MUTATIONS:
        src = sources[fname]
        assert old in src, f"Missing target for {mname} in {fname}"
        mut_src = src.replace(old, new, 1)
        try:
            _run_with_mutated(fname, mut_src)
            survived.append(mname)
        except BaseException:
            killed += 1
    print(f"mutants planted: {planted}, killed: {killed}")
    if survived:
        print(f"SURVIVED: {survived}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
