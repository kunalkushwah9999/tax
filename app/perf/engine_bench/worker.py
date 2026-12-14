"""Sidecar worker for the ADR-013 benchmark: 4-byte big-endian length + UTF-8 JSON frames on stdin/stdout.
Run as `python3 -I worker.py`. Never crashes on bad input: every failure becomes an error frame."""
import importlib.util, json, os, struct, sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("ref_pack", os.path.join(HERE, "ref_pack.py"))
rp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rp)
MAX_FRAME = 1_000_000


def main():
    rin, rout = sys.stdin.buffer, sys.stdout.buffer
    while True:
        hdr = rin.read(4)
        if len(hdr) < 4:
            return
        (n,) = struct.unpack(">I", hdr)
        if n > MAX_FRAME:
            return  # protocol violation: drop the worker, the supervisor restarts it
        payload = rin.read(n)
        if len(payload) < n:
            return
        try:
            req = json.loads(payload.decode("utf-8"))
            out = rp.compute(req, req.get("repeat", 1) if isinstance(req, dict) else 1)
        except rp.PackError as e:
            out = {"error": {"code": e.code}}
        except Exception:
            out = {"error": {"code": "ENGINE_ERROR"}}
        data = json.dumps(out, separators=(",", ":")).encode("utf-8")
        rout.write(struct.pack(">I", len(data)) + data)
        rout.flush()


if __name__ == "__main__":
    main()
