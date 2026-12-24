"""AutoCA v7 Local PDF / Form 16 / CAMS-KFintech CAS Text Extractor (zero cloud upload, exact Decimal)."""
from __future__ import annotations

from decimal import Decimal
import re
import shutil
import subprocess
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
        try:
            proc = subprocess.run(
                [pdftotext, "-layout", "-nopgbrk", "-", "-"],
                input=pdf_bytes,
                capture_output=True,
                timeout=5,  # not money
                check=False,
            )
            if proc.returncode == 0:
                text = proc.stdout.decode("utf-8", errors="ignore").strip()
                method = "pdftotext_local"
            elif b"Incorrect password" in proc.stderr or b"Encrypted" in proc.stderr:
                return {"ok": False, "code": "PDF_ENCRYPTED_DECRYPT_REQUIRED", "message": "Encrypted PDF requires local decryption.", "text": ""}
        except subprocess.TimeoutExpired:
            return {"ok": False, "code": "PDF_TIMEOUT", "message": "Local PDF extraction timed out.", "text": ""}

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
