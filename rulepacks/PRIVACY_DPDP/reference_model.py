"""Reference model for the PRIVACY_DPDP data inventory and retention skeleton.

``validate`` is pure: no I/O, no clock, and it never mutates its inputs. The rule ids
R-PRIV-01 .. R-PRIV-14 are consistency rules of this pack, not legal rules.
``load_pack`` is the only function that reads files, and it reads only inside the pack folder.
Standard library only (STANDARDS s7).
"""
from __future__ import annotations

from decimal import Decimal
import json
import os
import re
from typing import Any, Dict, Iterator, List, Set

BASIS_VALUES = ("STATED_IN_CONTEXT", "INFERRED_FROM_API", "NOT_IN_CONTEXT")
SENSITIVITY_VALUES = ("S1_LOW", "S2_PERSONAL", "S3_FINANCIAL", "S4_SECRET")
STORAGE_VALUES = ("PROCESS_MEMORY", "ENCRYPTED_RECORD_STORAGE", "PERSISTED_UNSPECIFIED", "NOT_STATED")
VISIBLE_VALUES = ("OWNER", "GRANTED_PREPARER", "ADMIN", "SERVER_ONLY", "NOT_STATED")
DECISION_OWNERS = ("LAWYER", "FOUNDER", "LEAD")
READING_VALUES = ("PRIMARY_TEXT_READ", "OFFICIAL_SUMMARY_READ", "SECONDARY_SOURCE", "EXCERPT", "MEMORY_ONLY")
SOURCE_KINDS = ("STATUTE", "RULE", "NOTIFICATION", "CIRCULAR", "FORM_INSTRUCTION", "OFFICIAL_PAGE", "STANDARD", "OTHER")
CLAIM_KEYS = ("independent_ca_approved", "official_utility_verified", "filing_ready",
              "public_release_authorized", "measured_scale_claim")
FORBIDDEN_WORDS = re.compile(r"\b(approved|verified|certified|compliant|filing-ready|production-ready)\b", re.IGNORECASE)
OQ_HEADING = re.compile(r"^## (OQ-\d{3})\s*$", re.MULTILINE)

PACK_FILES = ("pack.json", "data_inventory.json", "retention_schedule.json", "sources.json")


def _reject_duplicates(pairs):
    """object_pairs_hook that refuses a repeated key (ANN-003 item 5)."""
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate key in JSON object: %s" % key)
        out[key] = value
    return out


def loads_strict(text):
    """json.loads that rejects duplicate keys and preserves decimals without floats."""
    return json.loads(text, parse_float=Decimal, object_pairs_hook=_reject_duplicates)
DOC_FILES = ("README.md", "SPEC.md", "OPEN_QUESTIONS.md")


def _strings(obj: Any) -> Iterator[str]:
    """Yield every string value (not key) inside a JSON-like structure."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for key in sorted(obj):
            yield from _strings(obj[key])
    elif isinstance(obj, list):
        for value in obj:
            yield from _strings(value)


def _has_float(obj: Any) -> bool:
    """True if a float (or NaN) appears anywhere (STANDARDS s2: no floats)."""
    if isinstance(obj, float):
        return True
    if isinstance(obj, dict):
        return any(_has_float(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_float(v) for v in obj)
    return False


def validate(pack: Dict[str, Any], inventory: Dict[str, Any], retention: Dict[str, Any],
             sources: List[Dict[str, Any]], oq_ids: Set[str], documents: Dict[str, str]) -> List[Dict[str, str]]:
    """Return a sorted list of findings; an empty list means the files are consistent.

    Rules: R-PRIV-01 unique ids; R-PRIV-02 purposes; R-PRIV-03 retention reference; R-PRIV-04 enumerations;
    R-PRIV-05 unknowns need an open question; R-PRIV-06 open-question links both ways; R-PRIV-07 class membership;
    R-PRIV-08 legal drivers need a reading level; R-PRIV-09 claims and status; R-PRIV-10 forbidden words;
    R-PRIV-11 no floats; R-PRIV-12 flows; R-PRIV-13 source references; R-PRIV-14 source dates.
    """
    findings: List[Dict[str, str]] = []

    def add(code: str, rule: str, where: str, message: str) -> None:
        findings.append({"code": code, "rule_id": rule, "where": str(where), "message": message})

    items = inventory.get("items", [])
    purposes = inventory.get("purposes", [])
    flows = inventory.get("flows", [])
    classes = retention.get("classes", [])

    # R-PRIV-01
    for label, rows, key in (("item", items, "item_id"), ("purpose", purposes, "purpose_id"), ("flow", flows, "flow_id"),
                             ("retention class", classes, "retention_id"), ("source", sources, "id")):
        seen: Set[Any] = set()
        for row in rows:
            value = row.get(key)
            if value in seen:
                add("DUPLICATE_ID", "R-PRIV-01", value, "duplicate %s id" % label)
            seen.add(value)

    purpose_ids = {p.get("purpose_id") for p in purposes}
    item_ids = {i.get("item_id") for i in items}
    class_ids = {c.get("retention_id") for c in classes}
    source_ids = {s.get("id") for s in sources}
    referenced_oq: Set[str] = set(retention.get("pack_level_open_questions", []))

    class_of: Dict[str, List[str]] = {}
    for c in classes:
        for iid in c.get("item_ids", []):
            class_of.setdefault(iid, []).append(c.get("retention_id"))

    for it in items:
        iid = it.get("item_id")
        # R-PRIV-02
        ps = it.get("purposes", [])
        if not ps:
            add("NO_PURPOSE", "R-PRIV-02", iid, "item has no purpose")
        for p in ps:
            if p not in purpose_ids:
                add("UNKNOWN_PURPOSE", "R-PRIV-02", iid, "unknown purpose %s" % p)
        # R-PRIV-03
        if it.get("retention_ref") not in class_ids:
            add("UNKNOWN_RETENTION_REF", "R-PRIV-03", iid, "unknown retention class %s" % it.get("retention_ref"))
        # R-PRIV-04
        if it.get("basis") not in BASIS_VALUES:
            add("BAD_ENUM", "R-PRIV-04", iid, "basis %s" % it.get("basis"))
        if it.get("sensitivity_class") not in SENSITIVITY_VALUES:
            add("BAD_ENUM", "R-PRIV-04", iid, "sensitivity_class %s" % it.get("sensitivity_class"))
        for s in it.get("storage", []):
            if s not in STORAGE_VALUES:
                add("BAD_ENUM", "R-PRIV-04", iid, "storage %s" % s)
        if not it.get("storage"):
            add("BAD_ENUM", "R-PRIV-04", iid, "storage is empty")
        for v in it.get("visible_to", []):
            if v not in VISIBLE_VALUES:
                add("BAD_ENUM", "R-PRIV-04", iid, "visible_to %s" % v)
        if not it.get("visible_to"):
            add("BAD_ENUM", "R-PRIV-04", iid, "visible_to is empty")
        # R-PRIV-05
        unknown_present = (it.get("basis") != "STATED_IN_CONTEXT"
                           or "NOT_STATED" in it.get("storage", [])
                           or "NOT_STATED" in it.get("visible_to", [])
                           or str(it.get("protection_stated", "")).startswith("NOT_STATED"))
        if unknown_present and not it.get("open_questions"):
            add("MISSING_OPEN_QUESTION", "R-PRIV-05", iid, "unknown or inferred item without an open question")
        # R-PRIV-06 (item side)
        for q in it.get("open_questions", []):
            referenced_oq.add(q)
            if q not in oq_ids:
                add("UNKNOWN_OPEN_QUESTION", "R-PRIV-06", iid, "unknown open question %s" % q)
        # R-PRIV-07 (item side)
        owners = class_of.get(iid, [])
        if it.get("retention_ref") not in owners:
            add("ITEM_NOT_IN_CLASS", "R-PRIV-07", iid, "item missing from class %s" % it.get("retention_ref"))
        if len(owners) > 1:
            add("ITEM_IN_MANY_CLASSES", "R-PRIV-07", iid, "item listed in %d classes" % len(owners))

    for c in classes:
        rid = c.get("retention_id")
        # R-PRIV-07 (class side)
        for iid in c.get("item_ids", []):
            if iid not in item_ids:
                add("UNKNOWN_ITEM", "R-PRIV-07", rid, "class lists unknown item %s" % iid)
        if c.get("proposed_retention") != "UNDECIDED":
            add("RETENTION_NOT_UNDECIDED", "R-PRIV-07", rid, "skeleton must stay UNDECIDED")
        if c.get("decision_owner") not in DECISION_OWNERS:
            add("BAD_ENUM", "R-PRIV-04", rid, "decision_owner %s" % c.get("decision_owner"))
        for q in c.get("open_questions", []):
            referenced_oq.add(q)
            if q not in oq_ids:
                add("UNKNOWN_OPEN_QUESTION", "R-PRIV-06", rid, "unknown open question %s" % q)
        # R-PRIV-08 and R-PRIV-13
        for d in c.get("candidate_drivers", []):
            if d.get("source_id") not in source_ids:
                add("UNKNOWN_SOURCE", "R-PRIV-13", rid, "unknown source %s" % d.get("source_id"))
            if d.get("reading") not in READING_VALUES:
                add("BAD_ENUM", "R-PRIV-04", rid, "driver reading %s" % d.get("reading"))
            if d.get("reading") != "PRIMARY_TEXT_READ" and d.get("status") != "NEEDS_VERIFICATION":
                add("DRIVER_STATUS_MISMATCH", "R-PRIV-08", rid, "non-primary reading must be NEEDS_VERIFICATION")

    for q in sorted(oq_ids - referenced_oq):
        add("UNREFERENCED_OPEN_QUESTION", "R-PRIV-06", q, "open question is not referenced by any item or class")

    # R-PRIV-12
    for fl in flows:
        for iid in fl.get("item_ids", []):
            if iid not in item_ids:
                add("UNKNOWN_ITEM", "R-PRIV-12", fl.get("flow_id"), "flow lists unknown item %s" % iid)
        if fl.get("basis") not in BASIS_VALUES:
            add("BAD_ENUM", "R-PRIV-04", fl.get("flow_id"), "flow basis %s" % fl.get("basis"))

    # R-PRIV-14
    for s in sources:
        if s.get("reading") not in READING_VALUES:
            add("BAD_ENUM", "R-PRIV-04", s.get("id"), "source reading %s" % s.get("reading"))
        if s.get("kind") not in SOURCE_KINDS:
            add("BAD_ENUM", "R-PRIV-04", s.get("id"), "source kind %s" % s.get("kind"))
        if s.get("reading") == "PRIMARY_TEXT_READ" and not s.get("checked_on"):
            add("SOURCE_DATE_MISSING", "R-PRIV-14", s.get("id"), "PRIMARY_TEXT_READ needs checked_on")
        if s.get("reading") == "MEMORY_ONLY" and s.get("checked_on"):
            add("SOURCE_DATE_UNEXPECTED", "R-PRIV-14", s.get("id"), "MEMORY_ONLY source must not carry a check date")

    # R-PRIV-09
    claims = pack.get("claims", {})
    if sorted(claims) != sorted(CLAIM_KEYS):
        add("CLAIM_KEYS", "R-PRIV-09", "pack.json", "claims keys differ from STANDARDS s2")
    for key in CLAIM_KEYS:
        if claims.get(key) is not False:
            add("CLAIM_TRUE", "R-PRIV-09", key, "claim must be false")
    if pack.get("status") != "DRAFT_UNAPPROVED":
        add("BAD_STATUS", "R-PRIV-09", "pack.json", "status must be DRAFT_UNAPPROVED")

    # R-PRIV-11
    for name, obj in (("pack", pack), ("inventory", inventory), ("retention", retention), ("sources", sources)):
        if _has_float(obj):
            add("FLOAT_FOUND", "R-PRIV-11", name, "float value present")

    # R-PRIV-10
    texts = dict(documents)
    for name, obj in (("pack", pack), ("inventory", inventory), ("retention", retention), ("sources", sources)):
        texts["json:" + name] = "\n".join(_strings(obj))
    for name in sorted(texts):
        match = FORBIDDEN_WORDS.search(texts[name])
        if match:
            add("FORBIDDEN_WORD", "R-PRIV-10", name, "found %r" % match.group(0))

    findings.sort(key=lambda f: (f["code"], f["where"], f["message"]))
    return findings


def oq_ids_from_markdown(text: str) -> Set[str]:
    """Open-question ids found as '## OQ-nnn' headings."""
    return set(OQ_HEADING.findall(text))


def load_pack(pack_dir: str) -> Dict[str, Any]:
    """Read the pack files from ``pack_dir`` (the only I/O in this module)."""
    def read(name: str) -> str:
        with open(os.path.join(pack_dir, name), "r", encoding="utf-8") as handle:
            return handle.read()

    docs = {name: read(name) for name in DOC_FILES}
    return {
        "pack": loads_strict(read("pack.json")),
        "inventory": loads_strict(read("data_inventory.json")),
        "retention": loads_strict(read("retention_schedule.json")),
        "sources": loads_strict(read("sources.json")),
        "oq_ids": oq_ids_from_markdown(docs["OPEN_QUESTIONS.md"]),
        "documents": docs,
    }
