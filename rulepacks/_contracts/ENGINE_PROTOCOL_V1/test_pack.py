"""Exhaustive test suite for ENGINE_PROTOCOL_V1 wire framing and correlation (stdlib only)."""

from __future__ import annotations

import copy
import io
import json
import random
import struct
import sys
import unittest
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

import reference_model as ep


class _ChunkedReader(io.RawIOBase):
    """Simulates a POSIX/Windows pipe returning at most `step` bytes per read."""

    def __init__(self, data: bytes, step: int = 2) -> None:
        self._buf = memoryview(data)
        self._pos = 0
        self._step = step

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        if self._pos >= len(self._buf):
            return b""
        n = len(self._buf) - self._pos if size < 0 else min(size, self._step, len(self._buf) - self._pos)
        out = bytes(self._buf[self._pos : self._pos + n])
        self._pos += n
        return out


class _NoAllocTrapReader(io.RawIOBase):
    """Fails the test if read_frame attempts to read past the 4-byte oversize header."""

    def __init__(self, hdr: bytes) -> None:
        self._hdr = hdr
        self._sent = False

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        if not self._sent:
            self._sent = True
            return self._hdr[:size] if size > 0 else self._hdr
        raise AssertionError(f"Attempted payload read of {size} after oversize header")


class TestEngineProtocolV1(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.vdir = PACK_DIR / "examples" / "valid"
        self.idir = PACK_DIR / "examples" / "invalid"
        self.ping_req = json.loads((self.vdir / "V01_ping_request.json").read_text(encoding="utf-8"))["message"]
        self.ping_resp = json.loads((self.vdir / "V02_ping_response.json").read_text(encoding="utf-8"))["message"]
        self.comp_req = json.loads((self.vdir / "V03_compute_request_with_pin.json").read_text(encoding="utf-8"))["message"]
        self.comp_resp = json.loads((self.vdir / "V05_compute_response_ok.json").read_text(encoding="utf-8"))["message"]

    def test_all_valid_examples_and_binary_roundtrip(self) -> None:
        files = sorted(self.vdir.glob("*.json"))
        self.assertGreaterEqual(len(files), 12)
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                ok, errors, summary = ep.validate_json(raw)
                self.assertTrue(ok, msg=f"{fp.name}: {errors}")
                env = ep.run_json(raw)
                self.assertEqual(env["status"], "CALCULATED_UNAPPROVED")
                self.assertTrue(env["results"]["valid"])
                for k, v in env["results"]["claims"].items():
                    self.assertIs(v, False, msg=k)

                msg = json.loads(raw.decode("utf-8"))["message"]
                framed = ep.encode_frame(msg)
                decoded = ep.decode_frame(framed)
                self.assertEqual(decoded, msg)
                # Read over 2-byte chunked stream
                stream_msg = ep.read_frame(_ChunkedReader(framed, step=2))
                self.assertEqual(stream_msg, msg)

    def test_all_invalid_examples(self) -> None:
        files = sorted(self.idir.glob("*.json"))
        self.assertGreaterEqual(len(files), 18)
        expected = {
            "I01_bad_op.json": "BAD_OP",
            "I02_short_request_id.json": "BAD_REQUEST_ID",
            "I03_bad_request_id_chars.json": "BAD_REQUEST_ID",
            "I04_bad_protocol_version.json": "BAD_PROTOCOL_VERSION",
            "I05_bad_period_compute_req.json": "BAD_PERIOD",
            "I06_non_bool_include_workings.json": "BAD_TYPE",
            "I07_non_dict_payload.json": "BAD_TYPE",
            "I08_bad_expected_sha.json": "INVALID_SHA256",
            "I09_ok_without_result.json": "OK_WITHOUT_RESULT",
            "I10_ok_with_error.json": "OK_WITH_ERROR",
            "I11_error_with_result.json": "ERROR_WITH_RESULT",
            "I12_disallowed_error_code.json": "BAD_ERROR_CODE",
            "I13_negative_duration_ms.json": "BAD_COUNTER",
            "I14_bool_calls_served.json": "BAD_COUNTER",
            "I15_empty_pack_manifest_on_ok.json": "BAD_PACK_MANIFEST",
            "I16_claim_non_bool_string.json": "CLAIM_FLAG_MUST_BE_FALSE",
            "I17_unknown_request_field.json": "UNKNOWN_FIELD",
            "I18_ping_bad_status.json": "BAD_STATUS",
        }
        for fp in files:
            with self.subTest(file=fp.name):
                raw = fp.read_bytes()
                ok, errors, _ = ep.validate_json(raw)
                self.assertFalse(ok, msg=f"{fp.name} unexpectedly passed")
                self.assertIn(expected[fp.name], {e["code"] for e in errors}, msg=errors)
                env = ep.run_json(raw)
                self.assertEqual(env["status"], "INPUT_REJECTED")

    def test_scenarios(self) -> None:
        scenarios = json.loads((PACK_DIR / "scenarios.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(scenarios), 12)
        for sc in scenarios:
            with self.subTest(scenario=sc["id"]):
                raw = (PACK_DIR / sc["file"]).read_bytes()
                ok, errors, _ = ep.validate_json(raw)
                if sc["expect_valid"]:
                    self.assertTrue(ok, msg=errors)
                else:
                    self.assertFalse(ok)
                    self.assertIn(sc["expected_code"], {e["code"] for e in errors})

    def test_wire_framing_guards_and_oom_trap(self) -> None:
        # Clean EOF at message boundary -> None
        self.assertIsNone(ep.read_frame(io.BytesIO(b"")))

        # Oversize header must abort BEFORE reading payload
        big_hdr = struct.pack(">I", ep.PARAMS["max_frame_bytes"] + 1)
        with self.assertRaises(ep.ProtocolError) as ctx_big:
            ep.read_frame(_NoAllocTrapReader(big_hdr))
        self.assertEqual(ctx_big.exception.code, "OVERSIZE_FRAME")

        # 0-length frame rejected
        with self.assertRaises(ep.ProtocolError) as ctx_zero:
            ep.read_frame(io.BytesIO(struct.pack(">I", 0) + b"{}"))
        self.assertEqual(ctx_zero.exception.code, "ZERO_LENGTH_FRAME")

        # Truncated header (2 bytes) & truncated payload
        with self.assertRaises(ep.ProtocolError) as ctx_th:
            ep.read_frame(io.BytesIO(b"\x00\x00"))
        self.assertEqual(ctx_th.exception.code, "TRUNCATED_FRAME")
        with self.assertRaises(ep.ProtocolError) as ctx_tp:
            ep.read_frame(io.BytesIO(struct.pack(">I", 20) + b'{"a":1}'))
        self.assertEqual(ctx_tp.exception.code, "TRUNCATED_FRAME")

        # decode_frame trailing bytes rejected
        good = ep.encode_frame(self.ping_req)
        with self.assertRaises(ep.ProtocolError) as ctx_trail:
            ep.decode_frame(good + b"extra")
        self.assertEqual(ctx_trail.exception.code, "TRAILING_BYTES")

        # encode_frame oversize rejected
        with self.assertRaises(ep.ProtocolError) as ctx_enc_big:
            ep.encode_frame({"blob": "x" * (ep.PARAMS["max_frame_bytes"] + 10)})
        self.assertEqual(ctx_enc_big.exception.code, "OVERSIZE_FRAME")

    def test_correlation_recycle_and_serve_stream_e2e(self) -> None:
        ok, errs = ep.correlate_exchange(self.ping_req, self.ping_resp)
        self.assertTrue(ok, msg=errs)
        ok_c, errs_c = ep.correlate_exchange(self.comp_req, self.comp_resp)
        self.assertTrue(ok_c, msg=errs_c)

        # Mismatched request_id or op fails correlation
        bad_id = copy.deepcopy(self.ping_resp)
        bad_id["request_id"] = "req_9999_other"
        ok_m, errs_m = ep.correlate_exchange(self.ping_req, bad_id)
        self.assertFalse(ok_m)
        self.assertEqual(errs_m[0]["code"], "REQUEST_ID_MISMATCH")

        bad_op = copy.deepcopy(self.comp_resp)
        bad_op["request_id"] = self.ping_req["request_id"]
        ok_o, errs_o = ep.correlate_exchange(self.ping_req, bad_op)
        self.assertFalse(ok_o)
        self.assertEqual(errs_o[0]["code"], "OP_MISMATCH")

        # Recycling thresholds
        self.assertFalse(ep.should_recycle_worker(9999))
        self.assertTrue(ep.should_recycle_worker(10000))
        with self.assertRaises(ep.ProtocolError):
            ep.should_recycle_worker(-1)
        with self.assertRaises(ep.ProtocolError):
            ep.should_recycle_worker(True)

        # serve_stream end-to-end across PING, COMPUTE OK, bad request (INPUT_REJECTED), boom (ENGINE_ERROR), SHUTDOWN
        comp_boom = copy.deepcopy(self.comp_req)
        comp_boom["request_id"] = "req_0003_boom"
        bad_req = {"op": "NOPE", "request_id": "req_0004_bad"}
        shut_req = {"protocol_version": "1.0", "request_id": "req_0005_shut", "op": "SHUTDOWN"}

        in_bytes = (
            ep.encode_frame(self.ping_req)
            + ep.encode_frame(self.comp_req)
            + ep.encode_frame(bad_req)
            + ep.encode_frame(comp_boom)
            + ep.encode_frame(shut_req)
        )
        out_buf = io.BytesIO()

        def handler(req):
            if req["request_id"] == "req_0003_boom":
                raise RuntimeError("boom")
            return {"status": "CALCULATED_UNAPPROVED", "total_tax": "12000.00"}

        calls = ep.serve_stream(
            _ChunkedReader(in_bytes, step=5),
            out_buf,
            handler,
            pack_manifest_sha256="a" * 64,
            pack_manifest=[{"pack_id": "DEDVIA_FY2526", "pack_version": "0.1.0"}],
        )
        self.assertEqual(calls, 2)
        out_buf.seek(0)
        r1 = ep.read_frame(out_buf)
        r2 = ep.read_frame(out_buf)
        r3 = ep.read_frame(out_buf)
        r4 = ep.read_frame(out_buf)
        r5 = ep.read_frame(out_buf)
        self.assertIsNone(ep.read_frame(out_buf))
        self.assertEqual((r1["status"], r1["op"]), ("OK", "PING"))
        self.assertTrue(ep.correlate_exchange(self.comp_req, r2)[0])
        self.assertEqual(r3["error"]["code"], "INPUT_REJECTED")
        self.assertEqual(r4["error"]["code"], "ENGINE_ERROR")
        self.assertEqual(r5["status"], "BYE")
        self.assertEqual(r5["calls_served"], 2)

    def test_hostile_json_and_python_inputs(self) -> None:
        vbytes = (self.vdir / "V01_ping_request.json").read_bytes()
        for label, raw, code in (
            ("bom", b"\xef\xbb\xbf" + vbytes, "BAD_JSON"),
            ("bad_utf8", b"\xff\xfe" + vbytes, "BAD_JSON"),
            ("trailing", vbytes + b"{}", "BAD_JSON"),
            ("dup_key", b'{"kind":"REQUEST","kind":"REQUEST"}', "DUPLICATE_KEY"),
            ("json_float", b'{"x":1.5}', "BAD_NUMBER"),
            ("json_nan", b'{"x":NaN}', "BAD_NUMBER"),
            ("oversize", b" " * (ep.PARAMS["max_frame_bytes"] + 1), "OVERSIZE_FRAME"),
            ("deep", '{"a":' * 34 + "1" + "}" * 34, "BAD_JSON"),
        ):
            with self.subTest(raw=label):
                ok, errs, _ = ep.validate_json(raw)
                self.assertFalse(ok)
                self.assertEqual(errs[0]["code"], code)

        def _wrap(msg):
            return {"kind": "RESPONSE", "message": msg}

        claim_true_resp = copy.deepcopy(self.ping_resp)
        claim_true_resp["claims"]["approved"] = not False
        self.assertFalse(ep.validate(_wrap(claim_true_resp))[0])

        float_resp = copy.deepcopy(self.comp_resp)
        float_resp["result"]["bad"] = float("1.5")  # not money
        self.assertFalse(ep.validate(_wrap(float_resp))[0])

        req_nl = copy.deepcopy(self.ping_req)
        req_nl["request_id"] = "req_0001_ping\n"
        self.assertFalse(ep.validate({"kind": "REQUEST", "message": req_nl})[0])

    def test_seeded_pipe_roundtrip_and_determinism(self) -> None:
        rng = random.Random(20261215)
        for trial in range(30):
            rid = f"req_{trial:04d}_{rng.randint(1000, 9999)}"
            msg = copy.deepcopy(self.comp_req)
            msg["request_id"] = rid
            msg["include_workings"] = (trial % 2 == 0)
            msg["payload"] = {"sal": f"{rng.randint(0, 5000000)}.00"}
            framed = ep.encode_frame(msg)
            back = ep.read_frame(_ChunkedReader(framed, step=rng.randint(1, 17)))
            self.assertEqual(back, msg)
            ok1, e1 = ep.validate_request(back)
            ok2, e2 = ep.validate_request(back)
            self.assertTrue(ok1, msg=e1)
            self.assertEqual((ok1, e1), (ok2, e2))


if __name__ == "__main__":
    unittest.main()
