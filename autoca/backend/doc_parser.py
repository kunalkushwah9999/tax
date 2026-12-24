"""AutoCA v7 Local PDF / Form 16 / CAMS-KFintech CAS Text Extractor (zero cloud upload, exact Decimal)."""
from __future__ import annotations

from decimal import Decimal
import os
import re
import select
import shutil
import subprocess
import threading
import time
from typing import Any
import zlib

MAX_PDF_BYTES = 5_242_880  # 5 MB
MAX_STREAM_OUT_BYTES = 4_194_304  # 4 MB per FlateDecode stream (anti-zip-bomb)
MAX_TOTAL_OUT_BYTES = 16_777_216  # 16 MB cumulative extracted text cap
ZERO = Decimal("0.00")

RE_MONEY = re.compile(r"(-?[0-9][0-9,]*(?:\.[0-9]{1,2})?)")


def _d(raw: str | None) -> Decimal:
    if not raw:
        return ZERO
    cleaned = raw.replace(",", "").strip()
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except Exception:
        return ZERO


def _m(v: Decimal) -> str:
    return f"{v.quantize(Decimal('0.01')):.2f}"


def _extract_pdf_flate_stdlib(pdf_bytes: bytes) -> tuple[str, bool]:
    """Bounded linear-time pure-stdlib PDF text extractor (prevents zip bombs & ReDoS)."""
    chunks: list[str] = []
    total_out = 0
    pos = 0
    n = len(pdf_bytes)
    while pos < n:
        s_idx = pdf_bytes.find(b"stream", pos)
        if s_idx == -1:
            break
        nl_idx = pdf_bytes.find(b"\n", s_idx + 6)
        if nl_idx == -1 or nl_idx - s_idx > 8:
            pos = s_idx + 6
            continue
        e_idx = pdf_bytes.find(b"endstream", nl_idx + 1)
        if e_idx == -1:
            break
        raw = pdf_bytes[nl_idx + 1:e_idx].rstrip(b"\r\n")
        pos = e_idx + 9
        data = raw
        try:
            decomp = zlib.decompressobj()
            data = decomp.decompress(raw, MAX_STREAM_OUT_BYTES + 1)
            if len(data) > MAX_STREAM_OUT_BYTES or decomp.unconsumed_tail:
                return "", True  # decompression bomb tripped
        except zlib.error:
            pass
        total_out += len(data)
        if total_out > MAX_TOTAL_OUT_BYTES:
            return "", True
        if b"BT" not in data or (b"Tj" not in data and b"TJ" not in data):
            continue
        for t in re.findall(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*Tj", data):
            txt = t.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
            chunks.append(txt.decode("latin-1", errors="ignore"))
        for arr in re.findall(rb"\[([^\]]{0,16384})\]\s*TJ", data, re.DOTALL):
            parts = [
                p.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\").decode("latin-1", errors="ignore")
                for p in re.findall(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)", arr)
            ]
            if parts:
                chunks.append("".join(parts))
    return "\n".join(chunks), False


def _run_pdftotext_capped(cmd: list[str], pdf_bytes: bytes, *, max_out_bytes: int = MAX_TOTAL_OUT_BYTES, timeout_s: float = 5.0) -> tuple[int, bytes, bytes, bool, bool]:  # not money
    """Run pdftotext with bounded stdout/stderr, stdin feeder thread, and hard timeout (zero temp files)."""
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None

    def _feed() -> None:
        try:
            proc.stdin.write(pdf_bytes)
        except (BrokenPipeError, OSError):
            pass
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass

    feeder = threading.Thread(target=_feed, daemon=True)
    feeder.start()
    out_chunks: list[bytes] = []
    err_chunks: list[bytes] = []
    out_len = 0
    err_len = 0
    bombed = False
    timed_out = False
    deadline = time.monotonic() + timeout_s
    open_fds: dict[int, str] = {proc.stdout.fileno(): "out", proc.stderr.fileno(): "err"}
    try:
        while open_fds:
            rem = deadline - time.monotonic()
            if rem <= 0:
                timed_out = True
                break
            ready, _, _ = select.select(list(open_fds.keys()), [], [], rem)
            if not ready:
                timed_out = True
                break
            for fd in ready:
                chunk = os.read(fd, 65536)
                if not chunk:
                    open_fds.pop(fd, None)
                    continue
                if open_fds[fd] == "out":
                    out_len += len(chunk)
                    if out_len > max_out_bytes:
                        bombed = True
                        break
                    out_chunks.append(chunk)
                else:
                    if err_len < 65536:
                        err_chunks.append(chunk[: 65536 - err_len])
                        err_len += len(chunk)
            if bombed:
                break
        if bombed or timed_out:
            proc.kill()
            proc.wait(timeout=1.0)  # not money
            return -1, b"", b"".join(err_chunks), bombed, timed_out
        rem = max(0.1, deadline - time.monotonic())  # not money
        try:
            rc = proc.wait(timeout=rem)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=1.0)  # not money
            return -1, b"", b"".join(err_chunks), False, True
        return rc, b"".join(out_chunks), b"".join(err_chunks), False, False
    finally:
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except OSError:
                pass
        feeder.join(timeout=0.5)  # not money


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> dict[str, Any]:
    """Extract text locally from a PDF using pdftotext (stdin, no temp files) or pure-stdlib fallback."""
    if not pdf_bytes.startswith(b"%PDF-"):
        return {"ok": False, "code": "NOT_A_PDF", "message": "Input does not start with %PDF- magic header.", "text": ""}
    if len(pdf_bytes) > MAX_PDF_BYTES:
        return {"ok": False, "code": "PDF_TOO_LARGE", "message": "PDF exceeds 5 MB safety cap.", "text": ""}
    if b"/Encrypt" in pdf_bytes:
        return {
            "ok": False,
            "code": "PDF_ENCRYPTED_DECRYPT_REQUIRED",
            "message": "Password-protected PDF detected — decrypt locally first (never upload passwords).",
            "text": "",
        }

    text = ""
    method = "stdlib_flate"
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        rc, out_b, err_b, bombed, timed_out = _run_pdftotext_capped(
            [pdftotext, "-layout", "-nopgbrk", "-", "-"],
            pdf_bytes,
            max_out_bytes=MAX_TOTAL_OUT_BYTES,
            timeout_s=5.0,  # not money
        )
        if timed_out:
            return {"ok": False, "code": "PDF_TIMEOUT", "message": "Local PDF extraction timed out.", "text": ""}
        if bombed:
            return {"ok": False, "code": "PDF_DECOMPRESSION_BOMB", "message": "PDF extracted output exceeds safe memory cap.", "text": ""}
        if rc == 0:
            text = out_b.decode("utf-8", errors="ignore").strip()
            method = "pdftotext_local"
        elif b"Incorrect password" in err_b or b"Encrypted" in err_b:
            return {"ok": False, "code": "PDF_ENCRYPTED_DECRYPT_REQUIRED", "message": "Encrypted PDF requires local decryption.", "text": ""}

    if not text:
        text, bombed = _extract_pdf_flate_stdlib(pdf_bytes)
        if bombed:
            return {"ok": False, "code": "PDF_DECOMPRESSION_BOMB", "message": "PDF compressed stream exceeds safe memory cap.", "text": ""}
        method = "stdlib_flate"

    if len(text) < 10:
        return {
            "ok": False,
            "code": "OCR_REQUIRED_SCANNED_PDF",
            "message": "No selectable text found (likely scanned image PDF). Run local OCR (e.g. Tesseract) or upload structured CSV/JSON.",
            "text": "",
        }
    return {"ok": True, "method": method, "chars": len(text), "text": text}


def _find_labeled_amount(text: str, patterns: list[str]) -> Decimal:
    for pat in patterns:
        m = re.search(pat + r"[^\d\n]{0,45}([0-9][0-9,]*(?:\.[0-9]{1,2})?)", text, re.IGNORECASE)
        if m:
            return _d(m.group(1))
    return ZERO


def parse_form16_text(text: str) -> dict[str, Any]:
    """Extract Form 16 Part A/B monetary fields from extracted text using deterministic regexes."""
    gross = _find_labeled_amount(text, [r"Salary as per provisions contained in sec\.?\s*17\s*\(\s*1\s*\)", r"Gross Salary"])
    perq = _find_labeled_amount(text, [r"Value of perquisites u/?s\.?\s*17\s*\(\s*2\s*\)", r"Perquisites"])
    hra = _find_labeled_amount(text, [r"House rent allowance(?:\s+under\s+section\s+10\s*\(\s*13A\s*\))?", r"HRA\s+Exempt"])
    pt = _find_labeled_amount(text, [r"Tax on employment u/?s\.?\s*16\s*\(\s*iii\s*\)", r"Professional Tax"])
    c80 = _find_labeled_amount(text, [r"section\s*80C(?:\s*/\s*80CCC)?", r"\b80C\b"])
    d80 = _find_labeled_amount(text, [r"section\s*80D", r"\b80D\b"])
    nps1b = _find_labeled_amount(text, [r"80CCD\s*\(\s*1B\s*\)"])
    nps2 = _find_labeled_amount(text, [r"80CCD\s*\(\s*2\s*\)"])
    tds = _find_labeled_amount(text, [r"Total\s+Tax\s+Deducted", r"TDS\s+Deducted", r"Tax\s+Deducted\s+at\s+Source"])

    return {
        "mode": "FORM16_TEXT_EXTRACT",
        "employer": {
            "gross_salary": _m(gross),
            "perquisites": _m(perq),
            "basic_plus_da": _m((gross * Decimal("0.50")).quantize(Decimal("0.01"))) if gross > ZERO else "0.00",
            "hra_received": _m(hra),
            "rent_paid": "0.00",
            "metro_city": False,
            "professional_tax": _m(pt),
            "employer_nps_80ccd2": _m(nps2),
        },
        "deductions": {"80C": _m(c80), "80D": _m(d80), "80CCD_1B": _m(nps1b)},
        "credits": {"tds": _m(tds)},
        "warnings": [
            "DRAFT extraction from Form 16 text — verify every figure against official signed Form 16 Part A & B before filing.",
            "Basic+DA defaulted to 50% of Gross Salary if not itemized; enter exact Basic+DA & Rent Paid if claiming HRA.",
        ],
    }


def parse_cas_text(text: str) -> dict[str, Any]:
    """Extract CAMS / KFintech Mutual Fund CAS summary gains, dividends, and TDS."""
    stcg_111a = ZERO
    ltcg_112a = ZERO
    ltcg_debt = ZERO
    dividends = ZERO
    tds = ZERO
    lines_matched = 0

    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        low = ln.lower()
        nums = RE_MONEY.findall(ln)
        if not nums:
            continue
        amt = _d(nums[-1])
        if "stcg" in low and ("equity" in low or "111a" in low):
            stcg_111a += amt
            lines_matched += 1
        elif "ltcg" in low and ("equity" in low or "112a" in low):
            ltcg_112a += amt
            lines_matched += 1
        elif "ltcg" in low and ("debt" in low or "112" in low):
            ltcg_debt += amt
            lines_matched += 1
        elif "dividend" in low or "idcw" in low:
            dividends += amt
            lines_matched += 1
        elif "tds" in low:
            tds += amt
            lines_matched += 1

    return {
        "mode": "CAMS_KFINTECH_CAS_TEXT",
        "lines_matched": lines_matched,
        "capital_gains": {
            "stcg_111a": _m(stcg_111a),
            "ltcg_112a": _m(ltcg_112a),
            "ltcg_112_no_index": _m(ltcg_debt),
        },
        "other_sources": {"dividends": _m(dividends)},
        "credits": {"tds": _m(tds)},
        "warnings": [
            "Summary-level CAS text parse — verify ISIN-level buy dates for 31-Jan-2018 grandfathering and FIFO lot matching.",
        ],
    }
