"""Versioned, immutable statutory rule registry & controlled recalculation diff (Phase B)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from typing import Any

PARAMS_DIR = Path(__file__).resolve().parent.parent / "cpp_engine"
ISO_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
PERIOD_RE = re.compile(r"^(FY|TY)(20[2-9][0-9])-([0-9]{2})$")

STATUTORY_ORDER: tuple[dict[str, str], ...] = (
    {"stage": "1", "rule_id": "R-CLASSIFY-PERIOD", "section": "FY/TY", "basis": "Income period determines ITA 1961 vs ITA 2025"},
    {"stage": "2", "rule_id": "R-HEAD-SALARY", "section": "s.15-17 / ITA2025 s.15-19", "basis": "Salary, HRA Rule 2A, s.16(ia), s.16(iii)"},
    {"stage": "3", "rule_id": "R-HEAD-HP", "section": "s.22-24 / ITA2025 s.20-22", "basis": "SOP/LOP, 30% std ded, s.24(b) interest cap"},
    {"stage": "4", "rule_id": "R-HEAD-BP", "section": "s.28/44AD/44ADA / ITA2025 s.26/58", "basis": "Presumptive 6%/8%/50%, regular & F&O"},
    {"stage": "5", "rule_id": "R-HEAD-CG", "section": "s.45-55/111A/112/112A/115BBH", "basis": "Class-specific CG rates, CII=376, VDA 30%"},
    {"stage": "6", "rule_id": "R-HEAD-OS", "section": "s.56-57/115BB/115BBJ", "basis": "Interest, dividends, family pension, windfalls"},
    {"stage": "7", "rule_id": "R-LOSS-SETOFF", "section": "s.70-74/s.80", "basis": "Intra-head -> inter-head -> BFLA (s.80 belated guard)"},
    {"stage": "8", "rule_id": "R-CH-VIA", "section": "Ch.VI-A / ITA2025 Ch.VIII", "basis": "Capped strictly at normal GTI; special-rate excluded"},
    {"stage": "9", "rule_id": "R-ROUND-288A", "section": "s.288A / ITA2025 s.516", "basis": "Total income rounded to nearest Rs 10"},
    {"stage": "10", "rule_id": "R-TAX-SLAB-SPEC", "section": "s.115BAC/FA2025 / ITA2025 s.202", "basis": "Basic exemption shift -> slab + special-rate tax"},
    {"stage": "11", "rule_id": "R-REBATE-SC-CESS", "section": "s.87A + Sch.I + Cess", "basis": "FA 2025 87A normal-only -> surcharge 15% cap & MR -> 4% cess"},
    {"stage": "12", "rule_id": "R-ROUND-288B", "section": "s.288B / ITA2025 s.517", "basis": "Tax payable/refund rounded to nearest Rs 10"},
)


@dataclass(frozen=True)
class RuleEntry:
    rule_id: str
    act: str
    period: str
    section: str
    effective_from: str
    effective_to: str
    reading_level: str
    status: str
    source_ref: str
    test_refs: tuple[str, ...]
    description: str

    def is_production_eligible(self) -> bool:
        return self.status == "APPROVED_FOR_PRODUCTION" and self.reading_level == "PRIMARY_TEXT_READ"


@dataclass(frozen=True)
class RuleSetRecord:
    period: str
    act: str
    assessment_year: str
    effective_from: str
    effective_to: str
    schema_version: str
    ruleset_sha256: str
    status: str
    params: dict[str, Any]
    rules: tuple[RuleEntry, ...]

    def metadata(self) -> dict[str, Any]:
        return {
            "period": self.period,
            "act": self.act,
            "assessment_year": self.assessment_year,
            "effective_from": self.effective_from,
            "effective_to": self.effective_to,
            "schema_version": self.schema_version,
            "ruleset_sha256": self.ruleset_sha256,
            "status": self.status,
            "production_eligible": False,
            "rule_count": len(self.rules),
        }


def _canonical_hash(obj: Any) -> str:
    txt = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=True)
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()


def _build_rules_for_pack(period: str, act: str, eff_from: str, eff_to: str, params: dict[str, Any], source_filename: str | None = None) -> tuple[RuleEntry, ...]:
    sec_map = params.get("section_map_ita_2025") or {}
    specs = [
        ("R-SAL-STD-DED", "16_ia", "salary", "Salary standard deduction & HRA Rule 2A", ("TD-VER-01", "TD-VER-02")),
        ("R-HP-CAP", "24_b", "house_property", "House property SOP cap & 30% LOP std deduction", ("TD-VER-02",)),
        ("R-BIZ-PRESUMPTIVE", "44AD", "business", "Presumptive 44AD (6%/8%) & 44ADA (50%) ceilings", ("TD-VER-02",)),
        ("R-CG-111A", "111A", "capital_gains", "STCG listed equity w/ STT special rate", ("TD-VER-02",)),
        ("R-CG-112A", "112A", "capital_gains", "LTCG listed equity w/ Rs 1.25L exemption", ("TD-VER-02",)),
        ("R-CG-112", "112", "capital_gains", "LTCG other assets & pre-2024 property CII option", ("TD-VER-02",)),
        ("R-CG-VDA", "115BBH", "capital_gains", "VDA / crypto 30% flat, zero loss set-off/carry-forward", ("TD-VER-02",)),
        ("R-SLAB-NEW", "115BAC", "slabs", "New/default regime slabs & surcharge marginal relief", ("TD-VER-01", "TD-VER-02")),
        ("R-REBATE-87A", "87A", "slabs", "Rebate u/s 87A normal slab tax only + marginal relief", ("TD-VER-01", "TD-VER-02")),
        ("R-ROUND-288A", "288A", "slabs", "Rounding total income to nearest Rs 10", ("TD-VER-01",)),
        ("R-ROUND-288B", "288B", "slabs", "Rounding total tax payable/refund to nearest Rs 10", ("TD-VER-01",)),
    ]
    out: list[RuleEntry] = []
    for rid, map_key, block, desc, tests in specs:
        mp = sec_map.get(map_key) or {}
        blk_rl = str((params.get(block) or {}).get("reading_level") or "NEEDS_VERIFICATION")
        rl = str(mp.get("reading_level") or blk_rl)
        sec_lbl = f"ITA2025 s.{mp.get('ita_2025')}" if act == "ITA_2025" and mp.get("ita_2025") else f"ITA1961 s.{map_key.replace('_', '(')}" + (")" if "_" in map_key else "")
        out.append(RuleEntry(
            rule_id=rid,
            act=act,
            period=period,
            section=sec_lbl,
            effective_from=eff_from,
            effective_to=eff_to,
            reading_level=rl,
            status="DRAFT_UNAPPROVED",
            source_ref=f"{block} in {source_filename or ('params_ty2627.json' if act == 'ITA_2025' else 'params_fy2526.json')}",
            test_refs=tests,
            description=desc,
        ))
    return tuple(out)


class RuleRegistry:
    """Immutable effective-dated statutory rule registry (never selects law from wall clock)."""

    def __init__(self, params_dir: Path = PARAMS_DIR) -> None:
        self._records: dict[str, RuleSetRecord] = {}
        self._rules_by_key: dict[tuple[str, str], RuleEntry] = {}
        self._aliases: dict[str, str] = {}
        for fp in sorted(Path(params_dir).glob("params_*.json")):
            raw_bytes = fp.read_bytes()
            parsed = json.loads(raw_bytes.decode("utf-8"), parse_float=Decimal)
            period = str(parsed.get("period") or "").strip()
            m = PERIOD_RE.fullmatch(period)
            if not m:
                continue
            start_y = int(m.group(2))
            eff_from = f"{start_y}-04-01"
            eff_to = f"{start_y + 1}-03-31"
            sha = _canonical_hash(parsed)
            act = str(parsed["act"])
            rules = _build_rules_for_pack(period, act, eff_from, eff_to, parsed, source_filename=fp.name)
            rec = RuleSetRecord(
                period=period,
                act=act,
                assessment_year=str(parsed["assessment_year"]),
                effective_from=eff_from,
                effective_to=eff_to,
                schema_version=str(parsed["schema_version"]),
                ruleset_sha256=sha,
                status="DRAFT_UNAPPROVED",
                params=parsed,
                rules=rules,
            )
            self._records[period] = rec
            p_up = period.upper()
            yy_s = m.group(2)[2:]
            yy_e = m.group(3)
            self._aliases[p_up] = period
            self._aliases[f"{m.group(1)}{yy_s}{yy_e}"] = period
            self._aliases[f"{m.group(2)}-{yy_e}"] = period
            self._aliases[f"{m.group(1)} {m.group(2)}-{yy_e}"] = period
            if period == "FY2025-26":
                self._aliases["AY2026-27"] = period
                self._aliases["ITA_1961"] = period
            elif period == "TY2026-27":
                self._aliases["ITA_2025"] = period
            for r in rules:
                self._rules_by_key[(period, r.rule_id)] = r

    def resolve_for_period(self, period: str | None = None, *, income_date: str | None = None) -> RuleSetRecord:
        """Select rule set strictly by income period or YYYY-MM-DD income date (Asia/Kolkata boundary)."""
        if income_date is not None:
            if not ISO_DATE_RE.fullmatch(income_date):
                raise ValueError(f"Invalid ISO income_date: {income_date!r}")
            dt = date.fromisoformat(income_date)  # validates calendar day
            ordered = sorted(self._records.values(), key=lambda r: r.effective_from)
            for rec in ordered:
                if date.fromisoformat(rec.effective_from) <= dt <= date.fromisoformat(rec.effective_to):
                    return rec
            span = f"{ordered[0].effective_from}..{ordered[-1].effective_to}" if ordered else "none"
            raise ValueError(f"Income date {income_date} outside supported statutory rule range ({span})")
        norm = str(period or "FY2025-26").strip().upper()
        canon = self._aliases.get(norm)
        if canon is not None and canon in self._records:
            return self._records[canon]
        raise ValueError(f"Unsupported tax period: {period!r}")

    def get_rule(self, period: str, rule_id: str) -> RuleEntry:
        rec = self.resolve_for_period(period)
        key = (rec.period, rule_id)
        if key not in self._rules_by_key:
            raise KeyError(f"Unknown rule_id {rule_id!r} for period {rec.period}")
        return self._rules_by_key[key]

    def verify_pinned_sha(self, period: str, expected_sha256: str) -> bool:
        rec = self.resolve_for_period(period)
        return rec.ruleset_sha256 == expected_sha256

    def catalog_summary(self) -> dict[str, Any]:
        return {
            "statutory_ordering": list(STATUTORY_ORDER),
            "rulesets": {p: rec.metadata() for p, rec in sorted(self._records.items())},
            "production_eligible_rules": sum(1 for r in self._rules_by_key.values() if r.is_production_eligible()),
            "total_rules": len(self._rules_by_key),
        }


def diff_computation_snapshots(old_snap: dict[str, Any], new_snap: dict[str, Any]) -> dict[str, Any]:
    """Controlled recalculation diff comparing historical vs recalculated snapshots without mutating either."""
    old_meta = old_snap.get("ruleset") or {}
    new_meta = new_snap.get("ruleset") or {}
    diffs: list[dict[str, str]] = []
    old_br = (old_snap.get("engine_result") or old_snap).get("by_regime") or {}
    new_br = (new_snap.get("engine_result") or new_snap).get("by_regime") or {}
    for rg in sorted(set(old_br.keys()) | set(new_br.keys())):
        ob = old_br.get(rg) if isinstance(old_br.get(rg), dict) else {}
        nb = new_br.get(rg) if isinstance(new_br.get(rg), dict) else {}
        for fld in sorted(set(ob.keys()) | set(nb.keys())):
            ov, nv = ob.get(fld), nb.get(fld)
            if isinstance(ov, (dict, list)) or isinstance(nv, (dict, list)):
                continue
            if str(ov) != str(nv):
                delta = "CHANGED"
                try:
                    if ov is not None and nv is not None:
                        delta = f"{Decimal(str(nv)) - Decimal(str(ov)):.2f}"
                except Exception:
                    pass
                diffs.append({"field": f"{rg}.{fld}", "old": str(ov), "new": str(nv), "delta": delta})
    return {
        "old_ruleset_sha256": old_meta.get("ruleset_sha256"),
        "new_ruleset_sha256": new_meta.get("ruleset_sha256"),
        "ruleset_changed": old_meta.get("ruleset_sha256") != new_meta.get("ruleset_sha256"),
        "difference_count": len(diffs),
        "differences": diffs,
    }
