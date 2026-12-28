"""Document extraction wrapper service (WP S01, wraps autoca/backend/doc_parser.py).

Emits canonical B02-aligned draft records with:
- source_file_sha256, parser_name, parser_version
- confidence class: EXACT (structured JSON/CSV), PATTERN (text PDF), LOW (OCR off by default)
- mandatory review-queue gate: NOTHING flows into RETURN_INPUT until human_approved=True
- strict byte/size/duplicate checks and offline-only execution (zero network calls).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from typing import Any

SVC_DIR = Path(__file__).resolve().parent
REPO_ROOT = SVC_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoca.backend.doc_parser import extract_text_from_pdf_bytes  # noqa: E402

PARSER_NAME = "taxdesk-docextract"
PARSER_VERSION = "1.0.0"
MAX_INPUT_BYTES = 5_242_880
RE_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
RE_TAN = re.compile(r"\b[A-Z]{4}[0-9]{5}[A-Z]\b")
RE_FY = re.compile(r"(?:FY|AY)\s*(20[2-3][0-9]-[0-9]{2})")
RE_GROSS_SAL = re.compile(r"gross\s+salary[^0-9]{0,25}([0-9][0-9,]*(?:\.[0-9]{2})?)", re.IGNORECASE)
RE_TDS = re.compile(r"total\s+tds[^0-9]{0,25}([0-9][0-9,]*(?:\.[0-9]{2})?)", re.IGNORECASE)


@dataclass
class ExtractedField:
    field_name: str
    value: Any
    source_locator: str
    confidence: str  # EXACT | PATTERN | LOW
    validation_status: str  # VALID | FAILED_VALIDATION | UNVERIFIED
    requires_human_review: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "field_name": self.field_name,
            "value": self.value,
            "source_locator": self.source_locator,
            "confidence": self.confidence,
            "validation_status": self.validation_status,
            "requires_human_review": self.requires_human_review,
        }


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract_structured_json(raw: bytes, doc_type: str = "AIS_JSON") -> dict[str, Any]:
    if len(raw) > MAX_INPUT_BYTES:
        return {"ok": False, "code": "FILE_TOO_LARGE", "review_queue": [], "fields": []}
    if not raw.strip():
        return {"ok": False, "code": "EMPTY_FILE", "review_queue": [], "fields": []}
    def _no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f"DUPLICATE_KEY:{k}")
            obj[k] = v
        return obj

    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_dup_pairs)
    except ValueError as exc:
        code = "DUPLICATE_JSON_KEY" if "DUPLICATE_KEY:" in str(exc) else "INVALID_JSON"
        return {"ok": False, "code": code, "review_queue": [], "fields": []}
    except Exception:
        return {"ok": False, "code": "INVALID_JSON", "review_queue": [], "fields": []}
    if not isinstance(doc, dict):
        return {"ok": False, "code": "UNRECOGNISED_LAYOUT", "review_queue": [], "fields": []}

    sha = _sha256_hex(raw)
    fields: list[ExtractedField] = []
    for k, v in sorted(doc.items()):
        vstat = "VALID"
        if k == "pan" and (not isinstance(v, str) or not RE_PAN.fullmatch(v)):
            vstat = "FAILED_VALIDATION"
        if k == "tan" and (not isinstance(v, str) or not RE_TAN.fullmatch(v)):
            vstat = "FAILED_VALIDATION"
        fields.append(ExtractedField(
            field_name=k,
            value=v,
            source_locator=f"$.{k}",
            confidence="EXACT",
            validation_status=vstat,
            requires_human_review=True,
        ))
    review = [f.to_dict() for f in fields if f.validation_status != "VALID" or f.confidence != "EXACT" or f.requires_human_review]
    return {
        "ok": True,
        "doc_type": doc_type,
        "source_sha256": sha,
        "parser_name": PARSER_NAME,
        "parser_version": PARSER_VERSION,
        "ocr_enabled": False,
        "auto_applied_to_return": False,
        "status": "PENDING_HUMAN_REVIEW",
        "fields": [f.to_dict() for f in fields],
        "review_queue": review,
    }


def extract_broker_csv(raw: bytes) -> dict[str, Any]:
    if len(raw) > MAX_INPUT_BYTES:
        return {"ok": False, "code": "FILE_TOO_LARGE", "review_queue": [], "fields": []}
    if b"\x00" in raw:
        return {"ok": False, "code": "HOSTILE_BINARY_CONTENT", "review_queue": [], "fields": []}
    text = raw.decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return {"ok": False, "code": "UNRECOGNISED_LAYOUT", "review_queue": [], "fields": []}
    rows = list(reader)
    if len(rows) > 5000:
        return {"ok": False, "code": "ROW_LIMIT_EXCEEDED", "review_queue": [], "fields": []}
    fields: list[ExtractedField] = []
    for idx, row in enumerate(rows, start=1):
        # Flag CSV formula injection attempts (including leading whitespace / tab / CR).
        vstat = "VALID"
        for val in row.values():
            if isinstance(val, str) and val and (val[0] in ("=", "+", "-", "@", "\t", "\r") or val.lstrip()[:1] in ("=", "+", "-", "@")):
                vstat = "FAILED_VALIDATION"
        fields.append(ExtractedField(
            field_name=f"trade_row_{idx}",
            value=row,
            source_locator=f"csv:row:{idx}",
            confidence="EXACT",
            validation_status=vstat,
            requires_human_review=True,
        ))
    return {
        "ok": True,
        "doc_type": "BROKER_CSV",
        "source_sha256": _sha256_hex(raw),
        "parser_name": PARSER_NAME,
        "parser_version": PARSER_VERSION,
        "ocr_enabled": False,
        "auto_applied_to_return": False,
        "status": "PENDING_HUMAN_REVIEW",
        "fields": [f.to_dict() for f in fields],
        "review_queue": [f.to_dict() for f in fields],
    }


def extract_pdf_document(pdf_bytes: bytes, doc_type: str = "FORM_16") -> dict[str, Any]:
    if len(pdf_bytes) > MAX_INPUT_BYTES:
        return {"ok": False, "code": "FILE_TOO_LARGE", "review_queue": [], "fields": []}
    res = extract_text_from_pdf_bytes(pdf_bytes)
    if not res.get("ok"):
        return {
            "ok": False,
            "code": res.get("code", "PDF_PARSE_FAILED"),
            "ocr_enabled": False,
            "ocr_status": "NOT_RUN",
            "auto_applied_to_return": False,
            "fields": [],
            "review_queue": [],
        }
    text = str(res.get("text", ""))
    if not text.strip():
        return {
            "ok": False,
            "code": "SCANNED_PDF_OCR_OFF",
            "ocr_enabled": False,
            "ocr_status": "NOT_RUN",
            "auto_applied_to_return": False,
            "fields": [],
            "review_queue": [],
        }
    fields: list[ExtractedField] = []
    for label, rx in (("pan", RE_PAN), ("tan", RE_TAN), ("period", RE_FY), ("gross_salary", RE_GROSS_SAL), ("total_tds", RE_TDS)):
        m = rx.search(text)
        if m:
            val = m.group(1) if m.lastindex else m.group(0)
            fields.append(ExtractedField(
                field_name=label,
                value=val,
                source_locator=f"pdf:regex:{label}",
                confidence="PATTERN",
                validation_status="UNVERIFIED",
                requires_human_review=True,
            ))
    return {
        "ok": True,
        "doc_type": doc_type,
        "source_sha256": _sha256_hex(pdf_bytes),
        "parser_name": PARSER_NAME,
        "parser_version": PARSER_VERSION,
        "ocr_enabled": False,
        "auto_applied_to_return": False,
        "status": "PENDING_HUMAN_REVIEW",
        "fields": [f.to_dict() for f in fields],
        "review_queue": [f.to_dict() for f in fields],
    }


def apply_human_review(extraction: dict[str, Any], *, approved_by: str, approved_fields: list[str]) -> dict[str, Any]:
    """Only explicitly approved, VALID/UNVERIFIED fields leave the review queue (never FAILED_VALIDATION)."""
    if not approved_by.strip():
        raise ValueError("approved_by is required for audit trail")
    allow = set(approved_fields)
    accepted = []
    rejected = []
    for f in extraction.get("fields", []):
        if f["field_name"] in allow and f["validation_status"] != "FAILED_VALIDATION":
            accepted.append({**f, "approved_by": approved_by})
        else:
            rejected.append(f)
    return {
        "source_sha256": extraction.get("source_sha256"),
        "approved_by": approved_by,
        "accepted": accepted,
        "still_pending_or_failed": rejected,
    }
