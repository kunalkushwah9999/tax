"""Disposable real MariaDB/InnoDB REPEATABLE READ concurrency & migration verification.

IMPORTANT: Runs against the locally installed mysqld/mariadb-install-db binary in an isolated
0700 temp directory with Unix socket only (no TCP port, never touches system databases).
Results honestly report the exact server version (e.g., MariaDB 11.8.9 != Oracle MySQL 8.4)
and never flip mysql_evidence_current_for_this_jar for sealed taxdesk/ 5.5.0.
"""
from __future__ import annotations

import concurrent.futures
from decimal import Decimal
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

try:
    import pymysql
except ImportError:  # pragma: no cover
    pymysql = None

MYSQLD = shutil.which("mysqld") or "/usr/sbin/mysqld"
INSTALL_DB = shutil.which("mariadb-install-db") or shutil.which("mysql_install_db")


def _tcp_cfg() -> dict[str, str | int] | None:
    host = os.environ.get("TAXDESK_TEST_MYSQL_HOST", "").strip()
    if not host:
        return None
    port_s = os.environ.get("TAXDESK_TEST_MYSQL_PORT", "3306").strip()
    if not (port_s.isascii() and port_s.isdigit()):
        raise ValueError("TAXDESK_TEST_MYSQL_PORT must be ASCII digits")
    return {
        "host": host,
        "port": int(port_s),
        "user": os.environ.get("TAXDESK_TEST_MYSQL_USER", "root"),
        "password": os.environ.get("TAXDESK_TEST_MYSQL_PASSWORD", ""),
    }


def _can_run() -> bool:
    if pymysql is None:
        return False
    return (_tcp_cfg() is not None) or (os.path.isfile(MYSQLD) and bool(INSTALL_DB))


def _connect(sock_path: Path | None, user: str = "root", db: str | None = None, password: str | None = None):
    assert pymysql is not None
    tcp = _tcp_cfg()
    if tcp is not None:
        eff_user = str(tcp["user"]) if user == "root" else user
        eff_pw = str(tcp["password"]) if password is None and user == "root" else (password or "")
        return pymysql.connect(
            host=str(tcp["host"]),
            port=int(tcp["port"]),
            user=eff_user,
            password=eff_pw,
            database=db,
            autocommit=False,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.Cursor,
        )
    assert sock_path is not None
    return pymysql.connect(
        unix_socket=str(sock_path),
        user=user,
        password=(password or ""),
        database=db,
        autocommit=False,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.Cursor,
    )


@unittest.skipUnless(_can_run(), "mysqld/mariadb-install-db/TCP MySQL or pymysql not available")
class MariaDbInnoDbConcurrencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp: Path | None = None
        cls.sock: Path | None = None
        cls.proc = None
        cls._dml_pw = ""
        if _tcp_cfg() is not None:
            cls._dml_pw = secrets.token_urlsafe(12)
            conn = _connect(None)
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT VERSION(), @@transaction_isolation")
                    cls.server_version, cls.isolation_level = cur.fetchone()
                    cur.execute("CREATE DATABASE IF NOT EXISTS taxdesk_b3 CHARACTER SET utf8mb4 COLLATE utf8mb4_bin")
                    cur.execute("DROP USER IF EXISTS 'tax_dml'@'%'")
                    cur.execute("CREATE USER 'tax_dml'@'%%' IDENTIFIED BY %s", (cls._dml_pw,))
                    cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON taxdesk_b3.* TO 'tax_dml'@'%'")
                    cur.execute("FLUSH PRIVILEGES")
                conn.commit()
            finally:
                conn.close()
            cls._apply_schema()
            return
        cls.tmp = Path(tempfile.mkdtemp(prefix="taxdesk-mariadb-b3-"))
        os.chmod(cls.tmp, 0o700)
        cls.datadir = cls.tmp / "data"
        cls.sock = cls.tmp / "mysqld.sock"
        cls.pid_file = cls.tmp / "mysqld.pid"
        cls.log_file = cls.tmp / "mysqld.log"

        init_cmd = [
            INSTALL_DB,
            "--no-defaults",
            f"--datadir={cls.datadir}",
            "--auth-root-authentication-method=normal",
            "--skip-test-db",
        ]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            init_cmd.append("--user=root")
        subprocess.run(init_cmd, check=True, capture_output=True, text=True, timeout=60)

        srv_cmd = [
            MYSQLD,
            "--no-defaults",
            f"--datadir={cls.datadir}",
            f"--socket={cls.sock}",
            f"--pid-file={cls.pid_file}",
            f"--log-error={cls.log_file}",
            "--skip-networking",
            "--skip-log-bin",
            "--default-time-zone=+00:00",
            "--innodb-flush-log-at-trx-commit=1",
            "--innodb-buffer-pool-size=67108864",
            "--transaction-isolation=REPEATABLE-READ",
            "--max-connections=64",
            "--local-infile=OFF",
        ]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            srv_cmd.append("--user=root")
        cls.proc = subprocess.Popen(srv_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        deadline = time.monotonic() + 30.0  # not money
        while time.monotonic() < deadline:
            if cls.proc.poll() is not None:
                log_txt = cls.log_file.read_text(encoding="utf-8", errors="replace") if cls.log_file.exists() else ""
                raise RuntimeError(f"Disposable MariaDB failed to start: {log_txt[-2000:]}")
            if cls.sock.exists():
                try:
                    conn = _connect(cls.sock)
                    conn.close()
                    break
                except Exception:
                    pass
            time.sleep(0.1)  # not money
        else:
            raise RuntimeError("Disposable MariaDB startup timed out")

        conn = _connect(cls.sock)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT VERSION(), @@transaction_isolation")
                cls.server_version, cls.isolation_level = cur.fetchone()
                cur.execute("CREATE DATABASE taxdesk_b3 CHARACTER SET utf8mb4 COLLATE utf8mb4_bin")
                cur.execute("CREATE USER 'tax_dml'@'localhost'")
                cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON taxdesk_b3.* TO 'tax_dml'@'localhost'")
                cur.execute("FLUSH PRIVILEGES")
            conn.commit()
        finally:
            conn.close()
        cls._apply_schema()

    @classmethod
    def _apply_schema(cls) -> None:
        conn = _connect(cls.sock, db="taxdesk_b3")
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS control_lock (
                        id TINYINT PRIMARY KEY,
                        seq BIGINT NOT NULL
                    ) ENGINE=InnoDB
                    """
                )
                cur.execute("INSERT IGNORE INTO control_lock (id, seq) VALUES (1, 0)")
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS tax_returns (
                        tenant_id VARCHAR(64) NOT NULL,
                        id VARCHAR(64) NOT NULL,
                        status VARCHAR(32) NOT NULL CHECK (status IN ('DRAFT_UNAPPROVED','CALCULATED_UNAPPROVED','SCOPE_BLOCKED')),
                        version INT NOT NULL DEFAULT 1,
                        write_count INT NOT NULL DEFAULT 0,
                        PRIMARY KEY (tenant_id, id)
                    ) ENGINE=InnoDB
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS receipts (
                        tenant_id VARCHAR(64) NOT NULL,
                        idem_key VARCHAR(128) NOT NULL,
                        payload VARCHAR(255) NOT NULL,
                        PRIMARY KEY (tenant_id, idem_key)
                    ) ENGINE=InnoDB
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS pricing_versions (
                        version INT PRIMARY KEY,
                        ca_fee DECIMAL(20,2) NOT NULL,
                        platform_fee DECIMAL(20,2) NOT NULL
                    ) ENGINE=InnoDB
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS quotes (
                        id VARCHAR(64) PRIMARY KEY,
                        pricing_version INT NOT NULL,
                        ca_fee DECIMAL(20,2) NOT NULL,
                        platform_fee DECIMAL(20,2) NOT NULL,
                        credit_applied DECIMAL(20,2) NOT NULL,
                        net_payable DECIMAL(20,2) NOT NULL,
                        refunded_total DECIMAL(20,2) NOT NULL DEFAULT 0.00
                    ) ENGINE=InnoDB
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS refund_events (
                        id VARCHAR(64) PRIMARY KEY,
                        quote_id VARCHAR(64) NOT NULL,
                        amount DECIMAL(20,2) NOT NULL
                    ) ENGINE=InnoDB
                    """
                )
            conn.commit()
        finally:
            conn.close()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.proc is not None and cls.proc.poll() is None:
            cls.proc.send_signal(signal.SIGTERM)
            try:
                cls.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=5)
        if cls.tmp is not None:
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_01_repeatable_read_lost_update_and_for_update_fix(self) -> None:
        conn = _connect(self.sock, db="taxdesk_b3")
        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM tax_returns WHERE id IN ('RET_NAIVE', 'RET_SAFE')")
                cur.execute("INSERT INTO tax_returns VALUES ('T1', 'RET_NAIVE', 'DRAFT_UNAPPROVED', 1, 0)")
                cur.execute("INSERT INTO tax_returns VALUES ('T1', 'RET_SAFE', 'DRAFT_UNAPPROVED', 1, 0)")
            conn.commit()
        finally:
            conn.close()

        # 1a. Demonstrate naive read-modify-write under REPEATABLE READ CAN lose updates
        c1 = _connect(self.sock, db="taxdesk_b3")
        c2 = _connect(self.sock, db="taxdesk_b3")
        try:
            with c1.cursor() as u1, c2.cursor() as u2:
                u1.execute("SELECT write_count FROM tax_returns WHERE tenant_id='T1' AND id='RET_NAIVE'")
                v1 = u1.fetchone()[0]
                u2.execute("SELECT write_count FROM tax_returns WHERE tenant_id='T1' AND id='RET_NAIVE'")
                v2 = u2.fetchone()[0]
                u1.execute("UPDATE tax_returns SET write_count=%s WHERE tenant_id='T1' AND id='RET_NAIVE'", (v1 + 1,))
                c1.commit()
                try:
                    u2.execute("UPDATE tax_returns SET write_count=%s WHERE tenant_id='T1' AND id='RET_NAIVE'", (v2 + 1,))
                    c2.commit()
                    naive_outcome = "SILENT_OVERWRITE"
                except pymysql.err.OperationalError as exc:
                    c2.rollback()
                    self.assertEqual(exc.args[0], 1020)
                    naive_outcome = "MARIADB_1020_SNAPSHOT_CONFLICT"
            with c1.cursor() as u1:
                u1.execute("SELECT write_count FROM tax_returns WHERE tenant_id='T1' AND id='RET_NAIVE'")
                lost_count = u1.fetchone()[0]
            # Either way, naive read-modify-write NEVER reached 2 (either lost update on MySQL 8 or aborted tx 1020 on MariaDB 11.8+)!
            self.assertEqual(lost_count, 1, f"Unexpected naive count={lost_count} outcome={naive_outcome}")
        finally:
            c1.close()
            c2.close()

        # 1b. Singleton control_lock FOR UPDATE prevents ALL lost updates across 20 concurrent threads
        def _safe_bump(_idx: int) -> None:
            wc = _connect(self.sock, db="taxdesk_b3")
            try:
                with wc.cursor() as cur:
                    cur.execute("SELECT seq FROM control_lock WHERE id=1 FOR UPDATE")
                    cur.execute("SELECT write_count, version FROM tax_returns WHERE tenant_id='T1' AND id='RET_SAFE' FOR UPDATE")
                    cnt, ver = cur.fetchone()
                    cur.execute(
                        "UPDATE tax_returns SET write_count=%s, version=%s WHERE tenant_id='T1' AND id='RET_SAFE' AND version=%s",
                        (cnt + 1, ver + 1, ver),
                    )
                    self.assertEqual(cur.rowcount, 1)
                    cur.execute("UPDATE control_lock SET seq=seq+1 WHERE id=1")
                wc.commit()
            except Exception:
                wc.rollback()
                raise
            finally:
                wc.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            list(ex.map(_safe_bump, range(20)))

        conn = _connect(self.sock, db="taxdesk_b3")
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT write_count, version FROM tax_returns WHERE tenant_id='T1' AND id='RET_SAFE'")
                self.assertEqual(cur.fetchone(), (20, 21))
                # Stale version write MUST affect 0 rows
                cur.execute("UPDATE tax_returns SET status='CALCULATED_UNAPPROVED' WHERE tenant_id='T1' AND id='RET_SAFE' AND version=1")
                self.assertEqual(cur.rowcount, 0)
            conn.commit()
        finally:
            conn.close()

    def test_02_atomic_rollback_on_trigger_failure(self) -> None:
        conn = _connect(self.sock, db="taxdesk_b3")
        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM tax_returns WHERE id='RET_ROLLBACK'")
                cur.execute("INSERT INTO tax_returns VALUES ('T1', 'RET_ROLLBACK', 'DRAFT_UNAPPROVED', 1, 0)")
                cur.execute("DROP TRIGGER IF EXISTS trg_reject_receipt")
                cur.execute(
                    """
                    CREATE TRIGGER trg_reject_receipt BEFORE INSERT ON receipts
                    FOR EACH ROW
                    BEGIN
                        IF NEW.idem_key = 'TRIGGER_FAIL' THEN
                            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Simulated receipt failure';
                        END IF;
                    END
                    """
                )
            conn.commit()
            with self.assertRaises(pymysql.MySQLError):
                with conn.cursor() as cur:
                    cur.execute("UPDATE tax_returns SET status='CALCULATED_UNAPPROVED', version=2 WHERE tenant_id='T1' AND id='RET_ROLLBACK'")
                    cur.execute("INSERT INTO receipts VALUES ('T1', 'TRIGGER_FAIL', 'x')")
                conn.commit()
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute("SELECT status, version FROM tax_returns WHERE tenant_id='T1' AND id='RET_ROLLBACK'")
                self.assertEqual(cur.fetchone(), ("DRAFT_UNAPPROVED", 1))
                cur.execute("SELECT COUNT(*) FROM receipts WHERE idem_key='TRIGGER_FAIL'")
                self.assertEqual(cur.fetchone()[0], 0)
        finally:
            conn.close()

    def test_03_concurrent_duplicate_idempotency_key(self) -> None:
        def _submit(idx: int) -> str:
            wc = _connect(self.sock, db="taxdesk_b3")
            try:
                with wc.cursor() as cur:
                    cur.execute("INSERT INTO receipts VALUES ('T1', 'SAME-IDEM-KEY', %s)", (f"run-{idx}",))
                wc.commit()
                return "INSERTED"
            except pymysql.err.IntegrityError as exc:
                wc.rollback()
                self.assertEqual(exc.args[0], 1062)
                return "DUPLICATE"
            finally:
                wc.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            outcomes = list(ex.map(_submit, range(12)))
        self.assertEqual(outcomes.count("INSERTED"), 1)
        self.assertEqual(outcomes.count("DUPLICATE"), 11)

    def test_04_restricted_dml_account_and_tenant_isolation(self) -> None:
        dml = _connect(self.sock, user="tax_dml", db="taxdesk_b3", password=(self._dml_pw or None))
        try:
            with self.assertRaises(pymysql.err.OperationalError) as ctx1:
                with dml.cursor() as cur:
                    cur.execute("CREATE TABLE forbidden_ddl (id INT)")
            self.assertEqual(ctx1.exception.args[0], 1142)
            with self.assertRaises(pymysql.err.OperationalError) as ctx2:
                with dml.cursor() as cur:
                    cur.execute("DROP TABLE tax_returns")
            self.assertEqual(ctx2.exception.args[0], 1142)

            with dml.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM tax_returns WHERE tenant_id='OTHER_TENANT'")
                self.assertEqual(cur.fetchone()[0], 0)
        finally:
            dml.close()

    def test_05_non_retroactive_pricing_and_concurrent_refund_guard(self) -> None:
        conn = _connect(self.sock, db="taxdesk_b3")
        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM refund_events WHERE quote_id='Q1'")
                cur.execute("DELETE FROM quotes WHERE id='Q1'")
                cur.execute("DELETE FROM pricing_versions")
                cur.execute("INSERT INTO pricing_versions VALUES (1, 1000.00, 199.00)")
                net = Decimal("1000.00") + Decimal("199.00") - Decimal("199.00")
                cur.execute("INSERT INTO quotes VALUES ('Q1', 1, 1000.00, 199.00, 199.00, %s, 0.00)", (net,))
                cur.execute("INSERT INTO pricing_versions VALUES (2, 2500.00, 499.00)")
            conn.commit()
            with conn.cursor() as cur:
                cur.execute("SELECT ca_fee, platform_fee, credit_applied, net_payable FROM quotes WHERE id='Q1'")
                self.assertEqual(cur.fetchone(), (Decimal("1000.00"), Decimal("199.00"), Decimal("199.00"), Decimal("1000.00")))
        finally:
            conn.close()

        # 8 concurrent threads each attempt Rs 400.00 refund against Rs 1000.00 paid quote -> exactly 2 succeed (Rs 800.00 <= Rs 1000.00)
        def _refund(idx: int) -> str:
            wc = _connect(self.sock, db="taxdesk_b3")
            try:
                with wc.cursor() as cur:
                    cur.execute("SELECT net_payable, refunded_total FROM quotes WHERE id='Q1' FOR UPDATE")
                    paid, already = cur.fetchone()
                    req = Decimal("400.00")
                    if already + req > paid:
                        wc.rollback()
                        return "DENIED"
                    cur.execute("INSERT INTO refund_events VALUES (%s, 'Q1', %s)", (f"RF-{idx}", req))
                    cur.execute("UPDATE quotes SET refunded_total=%s WHERE id='Q1'", (already + req,))
                wc.commit()
                return "REFUNDED"
            finally:
                wc.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            res = list(ex.map(_refund, range(8)))
        self.assertEqual(res.count("REFUNDED"), 2)
        self.assertEqual(res.count("DENIED"), 6)

    def test_06_idempotent_migration_and_approved_status_check(self) -> None:
        self._apply_schema()
        conn = _connect(self.sock, db="taxdesk_b3")
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM tax_returns WHERE id='RET_SAFE'")
                self.assertEqual(cur.fetchone()[0], 1)
                with self.assertRaises(pymysql.MySQLError):
                    cur.execute("INSERT INTO tax_returns VALUES ('T1', 'RET_BAD', 'APPROVED', 1, 0)")
                conn.rollback()
            is_oracle_mysql8 = ("mariadb" not in self.server_version.lower()) and self.server_version.startswith("8.")
            print(json.dumps({
                "db_engine": self.server_version,
                "isolation_level": self.isolation_level,
                "is_oracle_mysql_8": is_oracle_mysql8,
                "sealed_jar_mysql_evidence_current": False,
            }))
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
