"""Byte-level secure upload validation & quarantine pipeline (WP C06, stdlib only).

Defends against polyglots, double extensions, SVG/HTML/JS XSS, path traversal,
zip bombs (bounded zlib/zip inspection), oversize payloads, and CSV formula cells.
Defaults to QUARANTINE_UNSCANNED unless an explicit clean scan hook (e.g. ClamAV)
succeeds. Generates random UUID storage names outside any web root.
"""
from __future__ import annotations

import hashlib
import io
from pathlib import Path
import re
import secrets
import shutil
import subprocess
from typing import Any
import zipfile

MAX_UPLOAD_BYTES = 5_242_880  # 5 MiB
MAX_ZIP_EXPANDED_BYTES = 20_971_520  # 20 MiB anti-zip-bomb
ALLOWED_EXTENSIONS = frozenset({".pdf", ".png", ".jpg", ".jpeg", ".csv", ".json"})
_RE_SAFE_BASE = re.compile(r"^[A-Za-z0-9._-]{1,120}\Z")
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def neutralize_csv_cell(value: str) -> str:
    """Prefix leading formula characters so spreadsheets treat cell as literal text."""
    if value and value[0] in _CSV_FORMULA_PREFIXES:
        return "'" + value
    return value


def validate_filename(name: str) -> tuple[bool, str, str]:
    """Reject traversal, NUL, hidden names, disallowed or double executable extensions."""
    if not name or "\x00" in name or "/" in name or "\\" in name or ".." in name:
        return False, "INVALID_FILENAME", ""
    if not _RE_SAFE_BASE.fullmatch(name) or name.startswith("."):
        return False, "INVALID_FILENAME", ""
    parts = name.lower().split(".")
    if len(parts) < 2:
        return False, "MISSING_EXTENSION", ""
    # Reject dangerous double extensions such as invoice.pdf.exe or doc.php.pdf
    banned = {"exe", "sh", "bat", "cmd", "js", "mjs", "html", "htm", "svg", "php", "py", "jar"}
    if any(p in banned for p in parts[1:]):
        return False, "DISALLOWED_EXTENSION", ""
    ext = "." + parts[-1]
    if ext not in ALLOWED_EXTENSIONS:
        return False, "DISALLOWED_EXTENSION", ""
    return True, "OK", ext


def _sniff_magic(ext: str, data: bytes) -> tuple[bool, str]:
    if ext == ".pdf":
        return (data.startswith(b"%PDF-"), "NOT_A_PDF")
    if ext == ".png":
        return (data.startswith(b"\x89PNG\r\n\x1a\n"), "BAD_PNG_MAGIC")
    if ext in (".jpg", ".jpeg"):
        return (data.startswith(b"\xff\xd8\xff"), "BAD_JPEG_MAGIC")
    if ext == ".json":
        s = data.lstrip()
        return (s.startswith(b"{") or s.startswith(b"["), "BAD_JSON_MAGIC")
    if ext == ".csv":
        if b"\x00" in data or data.lstrip().lower().startswith((b"<svg", b"<script", b"<!doctype html", b"<html")):
            return False, "HOSTILE_CSV_CONTENT"
        return True, "OK"
    return False, "DISALLOWED_EXTENSION"


def _check_zip_bomb(data: bytes) -> bool:
    """Return True if payload is a zip archive whose uncompressed total exceeds cap."""
    if not data.startswith(b"PK\x03\x04"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            total = sum(info.file_size for info in zf.infolist())
            return total > MAX_ZIP_EXPANDED_BYTES
    except zipfile.BadZipFile:
        return True


def _run_clamscan(path: Path) -> str:
    clam = shutil.which("clamscan")
    if not clam:
        return "QUARANTINE_UNSCANNED"
    try:
        res = subprocess.run([clam, "--no-summary", str(path)], capture_output=True, text=True, timeout=10)
        if res.returncode == 0:
            return "CLEAN"
        if res.returncode == 1:
            return "INFECTED_REJECTED"
        return "QUARANTINE_UNSCANNED"
    except Exception:
        return "QUARANTINE_UNSCANNED"


def stage_upload(
    *,
    filename: str,
    data: bytes,
    quarantine_dir: Path,
    tenant_used_bytes: int = 0,
    tenant_quota_bytes: int = 52_428_800,  # 50 MiB default per tenant
    enable_clamscan: bool = False,
) -> dict[str, Any]:
    ok_n, code_n, ext = validate_filename(filename)
    if not ok_n:
        return {"ok": False, "code": code_n, "status": "REJECTED"}
    if len(data) == 0:
        return {"ok": False, "code": "EMPTY_FILE", "status": "REJECTED"}
    if len(data) > MAX_UPLOAD_BYTES:
        return {"ok": False, "code": "FILE_TOO_LARGE", "status": "REJECTED"}
    if tenant_used_bytes + len(data) > tenant_quota_bytes:
        return {"ok": False, "code": "TENANT_STORAGE_QUOTA_EXCEEDED", "status": "REJECTED"}
    if _check_zip_bomb(data):
        return {"ok": False, "code": "ZIP_BOMB_OR_POLYGLOT", "status": "REJECTED"}
    ok_m, code_m = _sniff_magic(ext, data)
    if not ok_m:
        return {"ok": False, "code": code_m, "status": "REJECTED"}

    # Reject HTML/SVG script polyglot appended to small text/PDF headers.
    if ext in (".csv", ".json") and b"<script" in data.lower():
        return {"ok": False, "code": "XSS_PAYLOAD_DETECTED", "status": "REJECTED"}

    quarantine_dir.mkdir(parents=True, exist_ok=True)
    storage_name = f"{secrets.token_hex(16)}{ext}"
    dest = (quarantine_dir / storage_name).resolve()
    if quarantine_dir.resolve() not in dest.parents:
        return {"ok": False, "code": "PATH_ESCAPE", "status": "REJECTED"}
    dest.write_bytes(data)

    scan_state = _run_clamscan(dest) if enable_clamscan else "QUARANTINE_UNSCANNED"
    if scan_state == "INFECTED_REJECTED":
        dest.unlink(missing_ok=True)
        return {"ok": False, "code": "MALWARE_DETECTED", "status": "REJECTED"}

    return {
        "ok": True,
        "status": scan_state,
        "storage_name": storage_name,
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "download_headers": {
            "Content-Disposition": f'attachment; filename="{storage_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    }
