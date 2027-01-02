"""AutoCA v7 Local PDF / Form 16 / CAMS-KFintech CAS Text Extractor (zero cloud upload, exact Decimal)."""
from __future__ import annotations

from decimal import Decimal
import os
import re
import select
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable
import zlib

MAX_PDF_BYTES = 5_242_880  # 5 MB
MAX_IMAGE_BYTES = 5_242_880  # 5 MB
MAX_IMAGE_DIM_PX = 10_000
MAX_STREAM_OUT_BYTES = 4_194_304  # 4 MB per FlateDecode stream (anti-zip-bomb)
MAX_TOTAL_OUT_BYTES = 16_777_216  # 16 MB cumulative extracted text cap
MAX_OCR_PAGES = 10
OCR_DPI = 200
OCR_LOW_CONF_THRESHOLD = 70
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


def parse_tesseract_tsv(tsv_text: str, *, low_conf_threshold: int = OCR_LOW_CONF_THRESHOLD) -> dict[str, Any]:
    """Parse Tesseract TSV output with integer confidence math (zero float money)."""
    lines_by_key: dict[tuple[str, str, str], list[str]] = {}
    conf_sum = 0
    word_count = 0
    low_tokens: list[dict[str, Any]] = []
    for idx, raw_ln in enumerate(tsv_text.splitlines()):
        if idx == 0 and raw_ln.startswith("level\t"):
            continue
        cols = raw_ln.split("\t")
        if len(cols) < 12 or cols[0] != "5":
            continue
        word = cols[11].strip()
        if not word:
            continue
        try:
            conf_int = int(Decimal(cols[10].strip()))
        except Exception:
            conf_int = -1
        if conf_int < 0:
            continue
        conf_int = min(100, conf_int)
        key = (cols[2], cols[3], cols[4])
        lines_by_key.setdefault(key, []).append(word)
        conf_sum += conf_int
        word_count += 1
        if conf_int < low_conf_threshold and len(low_tokens) < 50:
            low_tokens.append({"word": word[:64], "confidence": conf_int})
    text = "\n".join(" ".join(ws) for ws in lines_by_key.values()).strip()
    avg_conf = (conf_sum // word_count) if word_count > 0 else 0
    return {
        "text": text,
        "word_count": word_count,
        "avg_confidence": avg_conf,
        "low_confidence_count": len(low_tokens),
        "low_confidence_tokens": low_tokens,
    }


def _default_local_tesseract_runner(pdf_bytes: bytes, *, max_pages: int = MAX_OCR_PAGES, dpi: int = OCR_DPI, timeout_s: float = 15.0) -> dict[str, Any]:  # not money
    """Rasterize up to max_pages via pdftoppm and OCR via Tesseract in an auto-cleaned temp dir (zero cloud)."""
    pdftoppm = shutil.which("pdftoppm")
    tesseract = shutil.which("tesseract")
    if not pdftoppm or not tesseract:
        return {"ok": False, "code": "OCR_ENGINE_NOT_INSTALLED", "text": ""}
    deadline = time.monotonic() + timeout_s
    env = dict(os.environ)
    env["OMP_THREAD_LIMIT"] = "1"
    try:
        with tempfile.TemporaryDirectory(prefix="rtp_ocr_") as tmp:
            pdf_path = os.path.join(tmp, "in.pdf")
            with open(pdf_path, "wb") as fh:
                fh.write(pdf_bytes)
            rem = max(0.5, deadline - time.monotonic())  # not money
            r_ppm = subprocess.run(
                [pdftoppm, "-png", "-r", str(int(dpi)), "-f", "1", "-l", str(int(max_pages)), pdf_path, os.path.join(tmp, "pg")],
                capture_output=True,
                timeout=rem,
                env=env,
                check=False,
            )
            if r_ppm.returncode != 0:
                return {"ok": False, "code": "OCR_RASTERIZE_FAILED", "text": ""}
            imgs = sorted(f for f in os.listdir(tmp) if f.startswith("pg-") and f.endswith(".png"))[:max_pages]
            if not imgs:
                return {"ok": False, "code": "OCR_NO_PAGES_RENDERED", "text": ""}
            page_texts: list[str] = []
            low_tokens: list[dict[str, Any]] = []
            weighted_conf = 0
            total_words = 0
            pages_prov: list[dict[str, Any]] = []
            for p_idx, name in enumerate(imgs, start=1):
                rem = deadline - time.monotonic()
                if rem <= 0:
                    return {"ok": False, "code": "OCR_TIMEOUT", "text": ""}
                r_tess = subprocess.run(
                    [tesseract, os.path.join(tmp, name), "stdout", "--psm", "6", "-l", "eng", "tsv"],
                    capture_output=True,
                    timeout=rem,
                    env=env,
                    check=False,
                )
                if r_tess.returncode != 0:
                    return {"ok": False, "code": "OCR_EXECUTION_FAILED", "text": ""}
                parsed = parse_tesseract_tsv(r_tess.stdout.decode("utf-8", errors="ignore"))
                if parsed["text"]:
                    page_texts.append(parsed["text"])
                wc = int(parsed["word_count"])
                total_words += wc
                weighted_conf += int(parsed["avg_confidence"]) * wc
                for tok in parsed["low_confidence_tokens"]:
                    if len(low_tokens) < 50:
                        low_tokens.append({**tok, "page": p_idx})
                pages_prov.append({"page": p_idx, "chars": len(parsed["text"]), "empty": len(parsed["text"]) < 5, "avg_confidence": parsed["avg_confidence"]})
            full_text = "\n".join(page_texts).strip()
            if len(full_text) < 10:
                return {"ok": False, "code": "OCR_REQUIRED_SCANNED_PDF", "text": ""}
            avg_all = (weighted_conf // total_words) if total_words > 0 else 0
            return {
                "ok": True,
                "method": "tesseract_local_ocr",
                "chars": len(full_text),
                "page_count": len(imgs),
                "empty_pages": sum(1 for pg in pages_prov if pg["empty"]),
                "pages_provenance": pages_prov,
                "text": full_text,
                "untrusted_ocr_data": True,
                "human_confirmation_required": True,
                "auto_applied_to_tax_engine": False,
                "ocr_word_count": total_words,
                "ocr_avg_confidence": avg_all,
                "low_confidence_count": len(low_tokens),
                "low_confidence_tokens": low_tokens,
                "warnings": [
                    "UNTRUSTED LOCAL OCR output — manually confirm every tax amount against the original scanned document before filing.",
                ] + ([f"Low-confidence OCR tokens detected ({len(low_tokens)} below {OCR_LOW_CONF_THRESHOLD}% confidence)."] if low_tokens else []),
            }
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": "OCR_TIMEOUT", "text": ""}
    except OSError:
        return {"ok": False, "code": "OCR_ENGINE_ERROR", "text": ""}


def extract_text_from_pdf_bytes(
    pdf_bytes: bytes,
    *,
    enable_ocr: bool | None = None,
    ocr_runner: Callable[[bytes], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Extract text locally from a PDF using pdftotext (stdin, no temp files), stdlib fallback, or opt-in local Tesseract OCR."""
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
    raw_pages: list[str] = []
    method = "stdlib_flate"
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        rc, out_b, err_b, bombed, timed_out = _run_pdftotext_capped(
            [pdftotext, "-layout", "-", "-"],
            pdf_bytes,
            max_out_bytes=MAX_TOTAL_OUT_BYTES,
            timeout_s=5.0,  # not money
        )
        if timed_out:
            return {"ok": False, "code": "PDF_TIMEOUT", "message": "Local PDF extraction timed out.", "text": ""}
        if bombed:
            return {"ok": False, "code": "PDF_DECOMPRESSION_BOMB", "message": "PDF extracted output exceeds safe memory cap.", "text": ""}
        if rc == 0:
            full_s = out_b.decode("utf-8", errors="ignore")
            raw_pages = full_s.split("\f")
            if raw_pages and not raw_pages[-1].strip():
                raw_pages.pop()
            text = "\n".join(p.strip() for p in raw_pages if p.strip()).strip()
            method = "pdftotext_local"
        elif b"Incorrect password" in err_b or b"Encrypted" in err_b:
            return {"ok": False, "code": "PDF_ENCRYPTED_DECRYPT_REQUIRED", "message": "Encrypted PDF requires local decryption.", "text": ""}

    if not text:
        text, bombed = _extract_pdf_flate_stdlib(pdf_bytes)
        if bombed:
            return {"ok": False, "code": "PDF_DECOMPRESSION_BOMB", "message": "PDF compressed stream exceeds safe memory cap.", "text": ""}
        method = "stdlib_flate"
        raw_pages = [text] if text else []

    if len(text) < 10:
        has_ocr = bool(shutil.which("tesseract") and shutil.which("pdftoppm"))
        ocr_on = (os.environ.get("AUTOCA_LOCAL_OCR_ENABLED", "false").strip().lower() == "true") if enable_ocr is None else bool(enable_ocr)
        if ocr_on and (ocr_runner is not None or has_ocr):
            runner = ocr_runner or _default_local_tesseract_runner
            ocr_res = runner(pdf_bytes)
            if isinstance(ocr_res, dict) and ocr_res.get("ok") and len(str(ocr_res.get("text") or "")) >= 10:
                return {
                    **ocr_res,
                    "untrusted_ocr_data": True,
                    "human_confirmation_required": True,
                    "auto_applied_to_tax_engine": False,
                }
            code = str(ocr_res.get("code") or "OCR_REQUIRED_SCANNED_PDF") if isinstance(ocr_res, dict) else "OCR_REQUIRED_SCANNED_PDF"
            return {
                "ok": False,
                "code": code,
                "ocr_engine_available": has_ocr,
                "message": "Local OCR did not produce usable text; upload clearer scan or structured CSV/JSON.",
                "text": "",
            }
        return {
            "ok": False,
            "code": "OCR_REQUIRED_SCANNED_PDF",
            "ocr_engine_available": has_ocr,
            "message": "No selectable text found (likely scanned image PDF). Run local OCR (e.g. Tesseract) or upload structured CSV/JSON.",
            "text": "",
        }
    pages_prov = [
        {"page": idx + 1, "chars": len(p.strip()), "empty": len(p.strip()) < 5}
        for idx, p in enumerate(raw_pages[:100])
    ]
    return {
        "ok": True,
        "method": method,
        "chars": len(text),
        "page_count": len(raw_pages) or 1,
        "empty_pages": sum(1 for pg in pages_prov if pg["empty"]),
        "pages_provenance": pages_prov,
        "text": text,
    }


_RE_TRAILING_AMT = re.compile(r"(?:^|[\s₹:]|INR|Rs\.?)\s*([0-9]{1,3}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})|[0-9]{1,12}(?:\.[0-9]{1,2})?)\s*$", re.IGNORECASE)
_RE_DATE_OR_FY_TAIL = re.compile(r"(?:\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\b(?:19|20)\d{2}-\d{2}|\b(?:111A|112A|115BBH|80CCD))\s*$", re.IGNORECASE)


def _extract_line_amount(line: str) -> Decimal | None:
    """Prefer trailing tabular currency amount on a Form 16/CAS line, ignoring section numbers & dates."""
    s = line.strip()
    if not s or _RE_DATE_OR_FY_TAIL.search(s):
        return None
    m = _RE_TRAILING_AMT.search(s)
    if not m:
        return None
    cleaned = m.group(1).replace(",", "").strip()
    try:
        val = Decimal(cleaned).quantize(Decimal("0.01"))
        return val if val.is_finite() else None
    except Exception:
        return None


def _find_labeled_amount_opt(text: str, patterns: list[str]) -> Decimal | None:
    lines = text.splitlines()
    for pat in patterns:
        rx = re.compile(pat, re.IGNORECASE)
        for ln in lines:
            m = rx.search(ln)
            if not m:
                continue
            # 1) Immediate amount right after the label (handles two labels on one line, e.g. PDF text dump)
            tail = ln[m.end():]
            m2 = re.search(r"^\s*[:\-–₹\s]*(?:INR|Rs\.?)?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)\b", tail, re.IGNORECASE)
            if m2:
                cleaned = m2.group(1).replace(",", "").strip()
                try:
                    v2 = Decimal(cleaned).quantize(Decimal("0.01"))
                    if v2.is_finite():
                        return v2
                except Exception:
                    pass
            # 2) Otherwise prefer trailing tabular monetary column (immune to embedded sec. 17(1), 80CCC, 80CCD(1B))
            val = _extract_line_amount(tail)
            if val is not None:
                return val
    return None


def _opt_m(val: Decimal | None) -> str | None:
    return _m(val) if val is not None else None


def parse_form16_text(text: str) -> dict[str, Any]:
    """Extract Form 16 Part A/B and Indian salary-slip monetary fields deterministically (missing stays None)."""
    gross = _find_labeled_amount_opt(text, [
        r"Salary as per provisions contained in sec\.?\s*17\s*\(\s*1\s*\)",
        r"Gross\s+Salary",
        r"Gross\s+Earnings",
        r"Total\s+Earnings",
    ])
    perq = _find_labeled_amount_opt(text, [r"Value of perquisites u/?s\.?\s*17\s*\(\s*2\s*\)", r"Perquisites"])
    basic_da = _find_labeled_amount_opt(text, [r"Basic\s*\+\s*DA", r"Basic\s+Salary"])
    hra = _find_labeled_amount_opt(text, [
        r"House\s+rent\s+allowance(?:\s+under\s+section\s+10\s*\(\s*13A\s*\))?",
        r"HRA\s+Exempt",
        r"\bHRA\s+Received\b",
    ])
    pt = _find_labeled_amount_opt(text, [
        r"Tax on employment u/?s\.?\s*16\s*\(\s*iii\s*\)",
        r"Professional\s+Tax",
        r"\bProf\.?\s*Tax\b",
        r"\bPTax\b",
    ])
    c80 = _find_labeled_amount_opt(text, [
        r"section\s*80C(?:\s*/\s*80CCC)?(?![A-Z0-9])",
        r"\b80C(?:\s*/\s*80CCC)?\b",
        r"\b(?:Employee\s+)?(?:EPF|PF)\s+(?:Contribution|Deduction)\b",
    ])
    d80 = _find_labeled_amount_opt(text, [r"section\s*80D(?![A-Z0-9])", r"\b80D\b"])
    nps1b = _find_labeled_amount_opt(text, [r"80CCD\s*\(\s*1B\s*\)"])
    nps2 = _find_labeled_amount_opt(text, [r"80CCD\s*\(\s*2\s*\)"])
    tds = _find_labeled_amount_opt(text, [
        r"Total\s+Tax\s+Deducted",
        r"TDS\s+Deducted",
        r"TDS\s+on\s+Salary",
        r"Tax\s+Deducted\s+at\s+Source",
        r"\bIncome\s+Tax\s+Deducted\b",
    ])

    field_map: dict[str, Decimal | None] = {
        "employer.gross_salary": gross,
        "employer.perquisites": perq,
        "employer.basic_plus_da": basic_da,
        "employer.hra_received": hra,
        "employer.rent_paid": None,
        "employer.professional_tax": pt,
        "employer.employer_nps_80ccd2": nps2,
        "deductions.80C": c80,
        "deductions.80D": d80,
        "deductions.80CCD_1B": nps1b,
        "credits.tds": tds,
    }
    missing_fields = sorted(k for k, v in field_map.items() if v is None)
    field_status = {k: ("EXTRACTED" if v is not None else "MISSING_NOT_ZEROED") for k, v in sorted(field_map.items())}
    extracted_key_count = sum(1 for k in ("employer.gross_salary", "credits.tds") if field_map[k] is not None)
    total_extracted = sum(1 for v in field_map.values() if v is not None)
    confidence = "NONE" if total_extracted == 0 else ("MEDIUM" if extracted_key_count == 2 else "LOW")

    return {
        "mode": "FORM16_TEXT_EXTRACT",
        "untrusted_ocr_data": True,
        "human_confirmation_required": True,
        "auto_applied_to_tax_engine": False,
        "extraction_confidence": confidence,
        "missing_fields": missing_fields,
        "field_status": field_status,
        "employer": {
            "gross_salary": _opt_m(gross),
            "perquisites": _opt_m(perq),
            "basic_plus_da": _opt_m(basic_da),
            "hra_received": _opt_m(hra),
            "rent_paid": None,
            "metro_city": False,
            "professional_tax": _opt_m(pt),
            "employer_nps_80ccd2": _opt_m(nps2),
        },
        "deductions": {"80C": _opt_m(c80), "80D": _opt_m(d80), "80CCD_1B": _opt_m(nps1b)},
        "credits": {"tds": _opt_m(tds)},
        "warnings": [
            "UNTRUSTED DRAFT extraction from Form 16 text — human confirmation required for every field against official signed Form 16 Part A & B.",
            "Missing fields remain null (MISSING_NOT_ZEROED) and are never silently converted to 0.00.",
            "Basic+DA & Rent Paid are not inferred from Gross Salary; enter exact figures manually if claiming HRA.",
        ],
    }


def parse_cas_text(text: str) -> dict[str, Any]:
    """Extract CAMS / KFintech Mutual Fund CAS summary gains, dividends, and TDS (missing stays None)."""
    stcg_111a = ZERO
    ltcg_112a = ZERO
    ltcg_debt = ZERO
    dividends = ZERO
    tds = ZERO
    seen: dict[str, bool] = {
        "capital_gains.stcg_111a": False,
        "capital_gains.ltcg_112a": False,
        "capital_gains.ltcg_112_no_index": False,
        "other_sources.dividends": False,
        "credits.tds": False,
    }
    lines_matched = 0

    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        low = ln.lower()
        if _RE_DATE_OR_FY_TAIL.search(ln):
            continue
        amt = _extract_line_amount(ln)
        if amt is None:
            if re.search(r"(?:\bnil\b|\bn/?a\b|—|–|-)\s*$", ln, re.IGNORECASE):
                continue
            sanitized = re.sub(r"\b(?:u/?s\.?\s*)?(?:111A|112A|112|115BBH|115BBJ|194A|194S|194|80C(?:CD)?|26AS|24Q|26Q)\b", " ", ln, flags=re.IGNORECASE)
            nums = RE_MONEY.findall(sanitized)
            if not nums:
                continue
            cleaned = nums[-1].replace(",", "").strip()
            try:
                amt = Decimal(cleaned).quantize(Decimal("0.01"))
                if not amt.is_finite():
                    continue
            except Exception:
                continue
        if "stcg" in low and ("equity" in low or "111a" in low):
            stcg_111a += amt
            seen["capital_gains.stcg_111a"] = True
            lines_matched += 1
        elif "ltcg" in low and ("equity" in low or "112a" in low):
            ltcg_112a += amt
            seen["capital_gains.ltcg_112a"] = True
            lines_matched += 1
        elif "ltcg" in low and ("debt" in low or "112" in low):
            ltcg_debt += amt
            seen["capital_gains.ltcg_112_no_index"] = True
            lines_matched += 1
        elif "dividend" in low or "idcw" in low:
            dividends += amt
            seen["other_sources.dividends"] = True
            lines_matched += 1
        elif "tds" in low:
            tds += amt
            seen["credits.tds"] = True
            lines_matched += 1

    missing_fields = sorted(k for k, ok in seen.items() if not ok)
    field_status = {k: ("EXTRACTED" if ok else "MISSING_NOT_ZEROED") for k, ok in sorted(seen.items())}
    confidence = "NONE" if lines_matched == 0 else ("MEDIUM" if sum(seen.values()) >= 2 else "LOW")

    return {
        "mode": "CAMS_KFINTECH_CAS_TEXT",
        "untrusted_ocr_data": True,
        "human_confirmation_required": True,
        "auto_applied_to_tax_engine": False,
        "extraction_confidence": confidence,
        "missing_fields": missing_fields,
        "field_status": field_status,
        "lines_matched": lines_matched,
        "capital_gains": {
            "stcg_111a": _m(stcg_111a) if seen["capital_gains.stcg_111a"] else None,
            "ltcg_112a": _m(ltcg_112a) if seen["capital_gains.ltcg_112a"] else None,
            "ltcg_112_no_index": _m(ltcg_debt) if seen["capital_gains.ltcg_112_no_index"] else None,
        },
        "other_sources": {"dividends": _m(dividends) if seen["other_sources.dividends"] else None},
        "credits": {"tds": _m(tds) if seen["credits.tds"] else None},
        "warnings": [
            "UNTRUSTED summary-level CAS parse — human confirmation required; verify ISIN-level buy dates for 31-Jan-2018 grandfathering and FIFO lot matching.",
            "Missing fields remain null (MISSING_NOT_ZEROED) and are never silently converted to 0.00.",
        ],
    }


def detect_image_format(img_bytes: bytes) -> str | None:
    """Validate strictly by magic bytes (allows JPEG & PNG only; rejects SVG/HTML/GIF/fake extensions)."""
    if len(img_bytes) >= 8 and img_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(img_bytes) >= 3 and img_bytes[:3] == b"\xff\xd8\xff":
        return "jpeg"
    return None


def _png_dimensions(img_bytes: bytes) -> tuple[int, int] | None:
    if len(img_bytes) >= 24 and img_bytes[:8] == b"\x89PNG\r\n\x1a\n" and img_bytes[12:16] == b"IHDR":
        w = int.from_bytes(img_bytes[16:20], "big")
        h = int.from_bytes(img_bytes[20:24], "big")
        return w, h
    return None


def _jpeg_dimensions(img_bytes: bytes) -> tuple[int, int] | None:
    """Safely parse JPEG SOF marker dimensions (zero deps, bounded loop against malformed streams)."""
    n = len(img_bytes)
    if n < 4 or img_bytes[:2] != b"\xff\xd8":
        return None
    pos = 2
    sof_markers = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    steps = 0
    while pos + 3 < n and steps < 512:
        steps += 1
        if img_bytes[pos] != 0xFF:
            pos += 1
            continue
        while pos < n and img_bytes[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = img_bytes[pos]
        pos += 1
        if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7) or marker == 0x01:
            continue
        if marker == 0xDA:  # Start of Scan — stop before compressed data
            break
        if pos + 2 > n:
            break
        seg_len = int.from_bytes(img_bytes[pos : pos + 2], "big")
        if seg_len < 2 or pos + seg_len > n:
            break
        if marker in sof_markers and seg_len >= 7:
            h = int.from_bytes(img_bytes[pos + 3 : pos + 5], "big")
            w = int.from_bytes(img_bytes[pos + 5 : pos + 7], "big")
            return w, h
        pos += seg_len
    return None


def _default_local_tesseract_image_runner(img_bytes: bytes, fmt: str, *, timeout_s: float = 15.0) -> dict[str, Any]:  # not money
    """Run local Tesseract OCR directly on a validated JPEG/PNG photo in an auto-cleaned temp dir (zero cloud)."""
    tesseract = shutil.which("tesseract")
    if not tesseract:
        return {"ok": False, "code": "OCR_ENGINE_NOT_INSTALLED", "text": ""}
    ext = ".png" if fmt == "png" else ".jpg"
    env = dict(os.environ)
    env["OMP_THREAD_LIMIT"] = "1"
    try:
        with tempfile.TemporaryDirectory(prefix="rtp_img_ocr_") as tmp:
            img_path = os.path.join(tmp, f"photo{ext}")
            with open(img_path, "wb") as fh:
                fh.write(img_bytes)
            r_tess = subprocess.run(
                [tesseract, img_path, "stdout", "--psm", "6", "-l", "eng", "tsv"],
                capture_output=True,
                timeout=timeout_s,
                env=env,
                check=False,
            )
            if r_tess.returncode != 0:
                return {"ok": False, "code": "OCR_EXECUTION_FAILED", "text": ""}
            parsed = parse_tesseract_tsv(r_tess.stdout.decode("utf-8", errors="ignore"))
            full_text = parsed["text"]
            if len(full_text) < 10:
                return {"ok": False, "code": "OCR_NO_USABLE_TEXT", "text": ""}
            low_tokens = parsed["low_confidence_tokens"]
            return {
                "ok": True,
                "method": "tesseract_local_ocr",
                "chars": len(full_text),
                "text": full_text,
                "untrusted_ocr_data": True,
                "human_confirmation_required": True,
                "auto_applied_to_tax_engine": False,
                "ocr_word_count": int(parsed["word_count"]),
                "ocr_avg_confidence": int(parsed["avg_confidence"]),
                "low_confidence_count": len(low_tokens),
                "low_confidence_tokens": low_tokens,
                "warnings": [
                    "UNTRUSTED LOCAL OCR output — manually verify every number against your original photo before confirming.",
                ] + ([f"Low-confidence OCR tokens detected ({len(low_tokens)} below {OCR_LOW_CONF_THRESHOLD}% confidence)."] if low_tokens else []),
            }
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": "OCR_TIMEOUT", "text": ""}
    except OSError:
        return {"ok": False, "code": "OCR_ENGINE_ERROR", "text": ""}


def extract_text_from_image_bytes(
    img_bytes: bytes,
    *,
    enable_ocr: bool | None = None,
    ocr_runner: Callable[[bytes, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate JPG/PNG camera photo safely and run opt-in local Tesseract OCR (never uploads externally)."""
    fmt = detect_image_format(img_bytes)
    if fmt is None:
        return {
            "ok": False,
            "code": "NOT_A_SUPPORTED_IMAGE",
            "message": "Only valid JPEG (.jpg/.jpeg) or PNG (.png) photos are accepted.",
            "text": "",
        }
    if len(img_bytes) > MAX_IMAGE_BYTES:
        return {
            "ok": False,
            "code": "IMAGE_TOO_LARGE",
            "message": "Photo exceeds 5 MB safety limit. Retake at lower resolution or crop margins.",
            "text": "",
        }
    if fmt == "png":
        dims = _png_dimensions(img_bytes)
        if dims is None or dims[0] < 1 or dims[1] < 1:
            return {"ok": False, "code": "INVALID_PNG_HEADER", "message": "Corrupted PNG image header.", "text": ""}
        if dims[0] > MAX_IMAGE_DIM_PX or dims[1] > MAX_IMAGE_DIM_PX:
            return {
                "ok": False,
                "code": "IMAGE_DIMENSIONS_TOO_LARGE",
                "message": f"Photo exceeds {MAX_IMAGE_DIM_PX}×{MAX_IMAGE_DIM_PX} px safety cap.",
                "text": "",
            }
    elif fmt == "jpeg":
        dims = _jpeg_dimensions(img_bytes)
        if dims is not None and (dims[0] > MAX_IMAGE_DIM_PX or dims[1] > MAX_IMAGE_DIM_PX):
            return {
                "ok": False,
                "code": "IMAGE_DIMENSIONS_TOO_LARGE",
                "message": f"Photo exceeds {MAX_IMAGE_DIM_PX}×{MAX_IMAGE_DIM_PX} px safety cap.",
                "text": "",
            }

    has_ocr = bool(shutil.which("tesseract"))
    ocr_on = (os.environ.get("AUTOCA_LOCAL_OCR_ENABLED", "false").strip().lower() == "true") if enable_ocr is None else bool(enable_ocr)
    if not ocr_on and ocr_runner is None:
        return {
            "ok": False,
            "code": "OCR_DISABLED_LOCAL_ONLY",
            "format": fmt,
            "ocr_engine_available": has_ocr,
            "message": "Local offline OCR is disabled on this server (set AUTOCA_LOCAL_OCR_ENABLED=true with Tesseract installed to auto-fill automatically). Photo stays private — verify & enter values manually below.",
            "text": "",
        }
    if ocr_runner is None and not has_ocr:
        return {
            "ok": False,
            "code": "OCR_ENGINE_NOT_INSTALLED",
            "format": fmt,
            "ocr_engine_available": False,
            "message": "Local Tesseract OCR is not installed on this server. Photo stays private (zero cloud upload) — enter values from the photo preview below and click Confirm.",
            "text": "",
        }
    runner = ocr_runner or _default_local_tesseract_image_runner
    ocr_res = runner(img_bytes, fmt)
    if isinstance(ocr_res, dict) and ocr_res.get("ok") and len(str(ocr_res.get("text") or "")) >= 10:
        return {
            **ocr_res,
            "format": fmt,
            "ocr_engine_available": True,
            "untrusted_ocr_data": True,
            "human_confirmation_required": True,
            "auto_applied_to_tax_engine": False,
        }
    code = str(ocr_res.get("code") or "OCR_NO_USABLE_TEXT") if isinstance(ocr_res, dict) else "OCR_NO_USABLE_TEXT"
    return {
        "ok": False,
        "code": code,
        "format": fmt,
        "ocr_engine_available": has_ocr,
        "message": "Could not read clear text from this photo. Retake in good light or fill values from the preview below.",
        "text": "",
    }
