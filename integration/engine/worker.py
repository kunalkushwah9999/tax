"""ENGINE_PROTOCOL_V1 worker entrypoint and framed subprocess client (Python stdlib only)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import threading
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
EP_PATH = REPO_ROOT / "rulepacks" / "_contracts" / "ENGINE_PROTOCOL_V1" / "reference_model.py"
ORCH_PATH = ENGINE_DIR / "orchestrator.py"


def _load_local(name: str, path: Path) -> Any:
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def serve_stdio(in_stream: Any = None, out_stream: Any = None, *, repo_root: Path = REPO_ROOT) -> int:
    """Serve ENGINE_PROTOCOL_V1 frames on stdin/stdout until SHUTDOWN or clean EOF."""
    ep_mod = _load_local("taxdesk_worker_ep", EP_PATH)
    orch_mod = _load_local("taxdesk_worker_orch", ORCH_PATH)
    orch = orch_mod.Orchestrator(repo_root=repo_root)
    expected_bundle = orch.bundle_sha256
    pack_refs = orch.pack_ref_list

    def _handle_compute(req: dict[str, Any]) -> dict[str, Any]:
        req_bundle = req.get("expected_bundle_sha256")
        if req_bundle is not None and req_bundle != expected_bundle:
            raise ep_mod.ProtocolError(
                "MANIFEST_MISMATCH",
                "$.expected_bundle_sha256",
                f"Expected bundle {expected_bundle}, client requested {req_bundle}",
            )
        payload = req["payload"]
        res = orch.compute(
            payload,
            openapi=False,
            include_workings=bool(req.get("include_workings", True)),
        )
        if res.get("status") == "INPUT_REJECTED":
            err = res.get("results", {}).get("error", {})
            raise ep_mod.ProtocolError("INPUT_REJECTED", "$.payload", err.get("message", "Input rejected"))
        return res

    stdin_buf = sys.stdin.buffer if in_stream is None else in_stream
    stdout_buf = sys.stdout.buffer if out_stream is None else out_stream
    return ep_mod.serve_stream(
        stdin_buf,
        stdout_buf,
        _handle_compute,
        pack_manifest_sha256=expected_bundle,
        pack_manifest=pack_refs,
    )


@dataclass
class EngineWorkerClient:
    """Owns one isolated python -I -B worker subprocess communicating via ENGINE_PROTOCOL_V1."""

    repo_root: Path = REPO_ROOT
    max_calls_per_worker: int | None = None
    request_timeout_ms: int | None = 15000

    @property
    def pid(self) -> int | None:
        return None if self._proc is None else self._proc.pid

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def __post_init__(self) -> None:
        self.ep_mod = _load_local("taxdesk_client_ep", EP_PATH)
        cfg = json.loads((ENGINE_DIR / "config.json").read_text(encoding="utf-8"), parse_float=Decimal)
        if self.max_calls_per_worker is None:
            self.max_calls_per_worker = int(cfg["max_calls_per_worker"])
        self._proc: subprocess.Popen[bytes] | None = None
        self._calls_served = 0
        self._seq = 0
        self._ep_params = dict(self.ep_mod.PARAMS)
        self._ep_params["max_calls_per_worker"] = self.max_calls_per_worker

    def _next_req_id(self, prefix: str = "req") -> str:
        self._seq += 1
        return f"{prefix}_{self._seq:08d}"

    def start(self) -> None:
        if self._proc is not None:
            if self._proc.poll() is None:
                return
            self._close_pipes(self._proc)
            self._proc = None
        worker_script = str(Path(__file__).resolve())
        self._proc = subprocess.Popen(
            [sys.executable, "-I", "-B", worker_script, "--repo-root", str(self.repo_root)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self._calls_served = 0

    def _exchange(self, req: dict[str, Any]) -> dict[str, Any]:
        self.start()
        assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
        stdin_pipe = self._proc.stdin
        stdout_pipe = self._proc.stdout

        result_box: dict[str, Any] = {}

        def _io() -> None:
            try:
                self.ep_mod.write_frame(stdin_pipe, req)
                result_box["resp"] = self.ep_mod.read_frame(stdout_pipe)
            except BaseException as exc:
                result_box["err"] = exc

        if self.request_timeout_ms is not None and self.request_timeout_ms > 0:
            t = threading.Thread(target=_io, daemon=True)
            t.start()
            t.join(timeout=float(self.request_timeout_ms) / 1000.0)  # not money
            if t.is_alive():
                self.close(force=True)
                t.join(timeout=0.5)  # not money
                raise self.ep_mod.ProtocolError("WORKER_TIMEOUT", "$", f"Worker exceeded {self.request_timeout_ms}ms deadline")
        else:
            _io()

        if "err" in result_box:
            self.close(force=True)
            exc = result_box["err"]
            raise self.ep_mod.ProtocolError("ENGINE_UNAVAILABLE", "$", f"Worker IPC failed: {exc}") from exc
        resp = result_box.get("resp")
        if resp is None:
            self.close(force=True)
            raise self.ep_mod.ProtocolError("ENGINE_UNAVAILABLE", "$", "Worker closed stdout unexpectedly")
        ok, errs = self.ep_mod.correlate_exchange(req, resp)
        if not ok:
            self.close(force=True)
            raise self.ep_mod.ProtocolError("ENGINE_CONTRACT_VIOLATION", "$", errs[0]["message"])
        return resp

    def ping(self) -> dict[str, Any]:
        req = {"protocol_version": "1.0", "request_id": self._next_req_id("ping"), "op": "PING"}
        return self._exchange(req)

    def compute(
        self,
        payload: dict[str, Any],
        *,
        include_workings: bool = True,
        expected_bundle_sha256: str | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        if self.ep_mod.should_recycle_worker(self._calls_served, self._ep_params):
            self.close()
            self.start()
        rid = request_id or self._next_req_id("comp")
        req = {
            "protocol_version": "1.0",
            "request_id": rid,
            "op": "COMPUTE",
            "period": "FY2025-26",
            "include_workings": include_workings,
            "expected_bundle_sha256": expected_bundle_sha256,
            "payload": payload,
        }
        resp = self._exchange(req)
        self._calls_served += 1
        return resp

    def _close_pipes(self, proc: subprocess.Popen[bytes]) -> None:
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass

    def close(self, force: bool = False) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if not force and proc.poll() is None and proc.stdin is not None and proc.stdout is not None:
                req = {"protocol_version": "1.0", "request_id": self._next_req_id("stop"), "op": "SHUTDOWN"}
                self.ep_mod.write_frame(proc.stdin, req)
                proc.stdin.flush()
                proc.wait(timeout=3)
                self._close_pipes(proc)
                return
        except Exception:
            pass
        try:
            proc.kill()
            proc.wait(timeout=2)
        except Exception:
            pass
        self._close_pipes(proc)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = REPO_ROOT
    if len(args) >= 2 and args[0] == "--repo-root":
        root = Path(args[1]).resolve()
    serve_stdio(repo_root=root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
