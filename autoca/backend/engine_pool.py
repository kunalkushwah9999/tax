"""Thread-safe pool for persistent AutoCA C++20 exact-integer (__int128) daemon workers."""
from __future__ import annotations

from decimal import Decimal
import json
import os
from pathlib import Path
import queue
import re
import select
import subprocess
import threading
import time
from typing import Any

CPP_DIR = Path(__file__).resolve().parent.parent / "cpp_engine"
DEFAULT_BIN = CPP_DIR / "tax_engine"
DEFAULT_PARAMS = CPP_DIR / "params_fy2526.json"
_PERIOD_RE = re.compile(r"^(FY|TY)(20[2-9][0-9])-([0-9]{2})$")


def discover_params_by_period(cpp_dir: Path = CPP_DIR) -> dict[str, Path]:
    """Discover all versioned statutory params_*.json files by their declared period."""
    found: dict[str, Path] = {}
    if Path(cpp_dir).is_dir():
        for fp in sorted(Path(cpp_dir).glob("params_*.json")):
            try:
                meta = json.loads(fp.read_text(encoding="utf-8"))
                per = str(meta.get("period") or "").strip()
            except (OSError, ValueError):
                continue
            if _PERIOD_RE.fullmatch(per):
                found[per] = fp
    return found


def _build_period_aliases(periods: dict[str, Path]) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for per in periods:
        m = _PERIOD_RE.fullmatch(per)
        if not m:
            continue
        aliases[per.upper()] = per
        aliases[f"{m.group(1)}{m.group(2)[2:]}{m.group(3)}"] = per
        aliases[f"{m.group(2)}-{m.group(3)}"] = per
        aliases[f"{m.group(1)} {m.group(2)}-{m.group(3)}"] = per
        if per == "FY2025-26":
            aliases["AY2026-27"] = per
            aliases["ITA_1961"] = per
        elif per == "TY2026-27":
            aliases["ITA_2025"] = per
    return aliases


PARAMS_BY_PERIOD = discover_params_by_period(CPP_DIR)


class CppEngineRegistry:
    """Multi-act pool registry routing each versioned params_*.json period to warm C++20 daemons."""

    def __init__(self, size_per_period: int = 2, binary: Path = DEFAULT_BIN, params_dir: Path | None = None) -> None:
        self.binary = Path(binary)
        self.params_dir = Path(params_dir) if params_dir is not None else CPP_DIR
        self._params_by_period = discover_params_by_period(self.params_dir)
        self._aliases = _build_period_aliases(self._params_by_period)
        self.pools: dict[str, CppEnginePool] = {
            period: CppEnginePool(binary=self.binary, params_path=pp, size=size_per_period)
            for period, pp in self._params_by_period.items()
        }

    def warm(self) -> dict[str, int]:
        return {k: v.warm() for k, v in self.pools.items()}

    def get(self, period: str | None) -> CppEnginePool:
        key = str(period or "FY2025-26").strip().upper()
        canon = self._aliases.get(key)
        if canon is not None and canon in self.pools:
            return self.pools[canon]
        allowed = ", ".join(sorted(self.pools.keys()))
        raise ValueError(f"Unsupported tax period: {period!r} (allowed: {allowed})")

    def ping_all(self) -> bool:
        return all(p.ping() for p in self.pools.values())

    def stats(self) -> dict[str, Any]:
        return {k: v.stats() for k, v in self.pools.items()}

    def close(self) -> None:
        for p in self.pools.values():
            p.close()


class EngineError(RuntimeError):
    """Raised when the C++20 tax engine fails or returns invalid output."""


MAX_ENGINE_OUT_BYTES = 4_194_304  # 4 MB stdout cap per IPC response


class _CppWorker:
    def __init__(self, binary: Path, params_path: Path, timeout_s: float = 5.0) -> None:  # not money
        self.binary = binary
        self.params_path = params_path
        self.timeout_s = timeout_s
        self._proc: subprocess.Popen[bytes] | None = None
        self._calls = 0

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> None:
        if self.is_alive():
            return
        self.close(force=True)
        self._proc = subprocess.Popen(
            [str(self.binary), "--params", str(self.params_path), "--daemon"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self._calls = 0

    def exchange(self, line_bytes: bytes) -> dict[str, Any]:
        self.start()
        assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
        stdin_p = self._proc.stdin
        stdout_p = self._proc.stdout
        try:
            stdin_p.write(line_bytes + b"\n")
            stdin_p.flush()
            if hasattr(select, "select") and hasattr(stdout_p, "fileno"):
                # Fast path: zero thread spawn per IPC call (uses select timeout on pipe fd).
                chunks: list[bytes] = []
                deadline = time.monotonic() + self.timeout_s
                fd = stdout_p.fileno()
                while True:
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        raise TimeoutError("C++ engine timed out")
                    ready, _, _ = select.select([fd], [], [], rem)
                    if not ready:
                        raise TimeoutError("C++ engine timed out")
                    buf = os.read(fd, 65536)
                    if not buf:
                        break
                    nl = buf.find(b"\n")
                    if nl != -1:
                        chunks.append(buf[:nl])
                        if sum(len(c) for c in chunks) > MAX_ENGINE_OUT_BYTES:
                            raise EngineError("C++ engine response exceeded 4 MB cap")
                        if nl + 1 < len(buf):
                            # Store overflow bytes if ever pipelined
                            raise EngineError("Unexpected pipelined bytes from daemon")
                        break
                    chunks.append(buf)
                    if sum(len(c) for c in chunks) > MAX_ENGINE_OUT_BYTES:
                        raise EngineError("C++ engine response exceeded 4 MB cap")
                raw = b"".join(chunks)
            else:
                raw = stdout_p.readline(MAX_ENGINE_OUT_BYTES + 1)
                if len(raw) > MAX_ENGINE_OUT_BYTES:
                    raise EngineError("C++ engine response exceeded 4 MB cap")
        except TimeoutError as exc:
            self.close(force=True)
            raise EngineError(f"C++ engine timed out after {self.timeout_s}s") from exc
        except EngineError:
            self.close(force=True)
            raise
        except Exception as exc:
            self.close(force=True)
            raise EngineError(f"C++ engine IPC failed: {exc}") from exc
        if not raw:
            self.close(force=True)
            raise EngineError("C++ engine closed stdout unexpectedly")
        self._calls += 1
        try:
            return json.loads(raw.decode("utf-8"), parse_float=Decimal)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.close(force=True)
            raise EngineError(f"C++ engine returned invalid JSON: {exc}") from exc

    def ping(self) -> dict[str, Any]:
        return self.exchange(b'{"op":"PING"}')

    def compute(self, req: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(req, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        return self.exchange(payload)

    def close(self, force: bool = False) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if not force and proc.poll() is None and proc.stdin is not None:
                proc.stdin.write(b'{"op":"QUIT"}\n')
                proc.stdin.flush()
                proc.wait(timeout=1.5)  # not money
        except Exception:
            try:
                proc.kill()
                proc.wait(timeout=1.0)  # not money
            except Exception:
                pass
        for s in (proc.stdin, proc.stdout, proc.stderr):
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass


class CppEnginePool:
    """Bounded pool of warm C++20 tax_engine daemon subprocesses."""

    def __init__(
        self,
        binary: Path = DEFAULT_BIN,
        params_path: Path = DEFAULT_PARAMS,
        size: int = 4,
        timeout_s: float = 5.0,  # not money
    ) -> None:
        self.binary = Path(binary)
        self.params_path = Path(params_path)
        self.size = max(1, int(size))
        self.timeout_s = float(timeout_s)  # not money
        self._pool: queue.LifoQueue[_CppWorker] = queue.LifoQueue(maxsize=self.size)
        self._workers: list[_CppWorker] = []
        self._closed = False
        self._lock = threading.Lock()
        self._total_calls = 0
        self._total_us = 0
        for _ in range(self.size):
            w = _CppWorker(self.binary, self.params_path, self.timeout_s)
            self._workers.append(w)
            self._pool.put(w)

    def warm(self) -> int:
        got: list[_CppWorker] = []
        ok_count = 0
        for _ in range(self.size):
            try:
                got.append(self._pool.get(timeout=2.0))  # not money
            except queue.Empty:
                break
        try:
            for w in got:
                if w.ping().get("ok"):
                    ok_count += 1
        finally:
            for w in got:
                if not self._closed:
                    self._pool.put(w)
        return ok_count

    def ping(self) -> bool:
        try:
            w = self._pool.get(timeout=1.0)  # not money
        except queue.Empty:
            return False
        try:
            return bool(w.ping().get("ok"))
        except Exception:
            return False
        finally:
            if not self._closed:
                self._pool.put(w)

    def compute(self, req: dict[str, Any]) -> dict[str, Any]:
        try:
            w = self._pool.get(timeout=2.0)  # not money
        except queue.Empty:
            raise EngineError("Engine pool busy; retry shortly")
        t0 = time.monotonic()
        try:
            res = w.compute(req)
            elapsed_us = int((time.monotonic() - t0) * 1_000_000)  # not money
            with self._lock:
                self._total_calls += 1
                self._total_us += elapsed_us
            res["ipc_roundtrip_us"] = elapsed_us
            return res
        finally:
            if self._closed:
                w.close(force=True)
            else:
                self._pool.put(w)

    def batch_compute(self, reqs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Execute a sequence of simulations on one leased daemon worker with zero queue/thread churn."""
        try:
            w = self._pool.get(timeout=2.0)  # not money
        except queue.Empty:
            raise EngineError("Engine pool busy; retry shortly")
        t0 = time.monotonic()
        try:
            out = [w.compute(r) for r in reqs]
            elapsed_us = int((time.monotonic() - t0) * 1_000_000)  # not money
            with self._lock:
                self._total_calls += len(reqs)
                self._total_us += elapsed_us
            return out
        finally:
            if self._closed:
                w.close(force=True)
            else:
                self._pool.put(w)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            calls = self._total_calls
            avg_us = (self._total_us // calls) if calls else 0
        return {
            "engine": "autoca_cpp20_int128",
            "pool_size": self.size,
            "total_calls": calls,
            "avg_ipc_us": avg_us,
            "binary_exists": self.binary.is_file(),
        }

    def close(self) -> None:
        with self._lock:
            self._closed = True
            while not self._pool.empty():
                try:
                    self._pool.get_nowait().close()
                except Exception:
                    pass
            for w in self._workers:
                if w.is_alive():
                    w.close(force=True)


def from_return_input_v1(ri: dict[str, Any]) -> dict[str, Any]:
    """Translate legacy RETURN_INPUT_V1 payload into AutoCA v2 C++20 request shape."""
    emps = []
    for e in ri.get("salary_by_employer", []):
        emps.append(
            {
                "gross_salary": e.get("gross_salary_before_standard_deduction") or "0.00",
                "perquisites": "0.00",
                "basic_plus_da": e.get("basic_plus_da") or "0.00",
                "hra_received": e.get("hra_received") or "0.00",
                "rent_paid": e.get("rent_paid") or "0.00",
                "metro_city": bool(e.get("metro_city", False)),
                **({"city": str(e["city"]).strip()} if isinstance(e.get("city"), str) and e["city"].strip() else {}),
                "professional_tax": e.get("professional_tax") or "0.00",
                "employer_nps_80ccd2": e.get("employer_nps_80ccd2") or "0.00",
                "employer_type": e.get("employer_type") or "PRIVATE",
            }
        )
    hps = []
    for h in ri.get("house_properties", []):
        hps.append(
            {
                "type": h.get("type", "SELF_OCCUPIED"),
                "ownership_pct": int(Decimal(str(h.get("ownership_share_percent", "100")))),
                "annual_rent": h.get("rent_received_or_receivable") or "0.00",
                "municipal_taxes": h.get("municipal_taxes_paid") or "0.00",
                "interest_paid": h.get("interest_paid_current_year") or "0.00",
                "pre_construction_interest_one_fifth": "0.00",
                "repair_only_loan": bool(h.get("repair_only_loan", False)),
            }
        )
    os_in = ri.get("other_sources", {})
    raw_int = ri.get("interest", {})
    sav = os_in.get("interest_savings") or raw_int.get("eligible_savings") or "0.00"
    fd = os_in.get("interest_deposits") or raw_int.get("eligible_bank_fd") or "0.00"
    ded_in = ri.get("deductions", {})
    cr_in = ri.get("credits", {})
    fl_in = ri.get("filing", {})
    ex_in = ri.get("exempt_income_for_rate", {})
    scr = ri.get("screening", {})

    # Preserve explicit unmodelled 112A LTCG (e.g. G27) instead of silently dropping to 0.00!
    cg_out: dict[str, Any] = {}
    ui = ri.get("unmodelled_income")
    if isinstance(ui, dict) and str(ui.get("type") or "").upper() == "112A_LTCG" and ui.get("amount") not in (None, ""):
        cg_out["ltcg_112a"] = str(ui["amount"])

    return {
        "taxpayer": {
            "dob": ri.get("taxpayer", {}).get("dob", "1995-06-15"),
            "residency": ri.get("taxpayer", {}).get("residency", "ROR"),
        },
        "regime": ri.get("regime", "BOTH"),
        "filing": {
            "return_type": fl_in.get("return_type", "ORIGINAL"),
            "filing_date": fl_in.get("filing_date") or "",
            "due_date": fl_in.get("due_date") or "",
        },
        "employers": emps,
        "house_properties": hps,
        "business": {},
        "capital_gains": cg_out,
        "other_sources": {
            "interest_savings": sav,
            "interest_deposits": fd,
            "interest_refund": os_in.get("interest_refund") or "0.00",
            "dividends": os_in.get("dividends") or "0.00",
            "family_pension": os_in.get("family_pension") or "0.00",
            "gifts_non_relative": os_in.get("gifts_non_relative_total") or "0.00",
            "winnings_115bb": os_in.get("winnings") or "0.00",
            "online_games_115bbj": "0.00",
            "agricultural_income": ex_in.get("agricultural") or "0.00",
        },
        "deductions": {
            "80C": ded_in.get("80C") or "0.00",
            "80D": ded_in.get("80D") or "0.00",
            "80CCD_1B": ded_in.get("80CCD_1B") or "0.00",
        },
        "credits": {
            "tds": cr_in.get("tds") or "0.00",
            "tcs": cr_in.get("tcs") or "0.00",
            "advance_tax": cr_in.get("advance_tax") or "0.00",
            "self_assessment_tax": cr_in.get("self_assessment_tax") or "0.00",
        },
        "complexity": {
            "company_director": bool(scr.get("company_director", False)),
            "unlisted_equity": bool(scr.get("unlisted_equity", False)),
            "foreign_assets_or_income": bool(scr.get("foreign_income", False) or scr.get("foreign_assets", False)),
        },
    }
