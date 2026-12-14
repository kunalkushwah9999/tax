"""BENCH_ONLY stand-in pack for the ADR-013 micro-benchmark.
Every parameter below is INVENTED for benchmarking. It is NOT law and must never be reused as a tax rule (hard rule 4).
Money = two-decimal strings and Decimal (hard rule 5)."""
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

PACK_ID = "BENCH_REF"
PACK_VERSION = "0.0.0-bench"
BENCH_ONLY_NOT_LAW = {
    "NEW": {"std": "20000.00", "rebate_upto": "150000.00",
            "slabs": [("100000.00", "0"), ("400000.00", "10"), ("800000.00", "20"), (None, "30")]},
    "OLD": {"std": "10000.00", "rebate_upto": "100000.00",
            "slabs": [("50000.00", "0"), ("300000.00", "10"), ("600000.00", "25"), (None, "40")]},
}
CESS_PERCENT = Decimal("4")
ROUND_TO = Decimal("10")
MONEY_RE = re.compile(r"^(0|[1-9][0-9]{0,12})\.[0-9]{2}$")
CENT = Decimal("0.01")
MAX_REPEAT = 10000


class PackError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _money(s):
    if not isinstance(s, str) or not MONEY_RE.fullmatch(s):
        raise PackError("BAD_MONEY")
    return Decimal(s)


def _fmt(d):
    return format(d.quantize(CENT, rounding=ROUND_HALF_UP), "f")


def _round_ten(d):
    return (d / ROUND_TO).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * ROUND_TO


def _core(p, gross):
    std = Decimal(p["std"])
    taxable = _round_ten(max(Decimal("0"), gross - std))
    if taxable <= Decimal(p["rebate_upto"]):
        tax = Decimal("0")
    else:
        tax, lower = Decimal("0"), Decimal("0")
        for upper, rate in p["slabs"]:
            top = taxable if upper is None else min(taxable, Decimal(upper))
            if top > lower:
                tax += (top - lower) * Decimal(rate) / Decimal(100)
            if upper is None or taxable <= Decimal(upper):
                break
            lower = Decimal(upper)
    tax = tax.quantize(CENT, rounding=ROUND_HALF_UP)
    cess = (tax * CESS_PERCENT / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)
    total = _round_ten(tax + cess)
    return taxable, tax, cess, total


def compute(doc, repeat=1):
    if not isinstance(doc, dict):
        raise PackError("BAD_DOC")
    regime = doc.get("regime")
    if regime not in BENCH_ONLY_NOT_LAW:
        raise PackError("BAD_REGIME")
    salary, interest = _money(doc.get("salary")), _money(doc.get("interest"))
    if isinstance(repeat, bool) or not isinstance(repeat, int) or not 1 <= repeat <= MAX_REPEAT:
        raise PackError("BAD_REPEAT")
    with localcontext() as ctx:
        ctx.prec = 40
        p = BENCH_ONLY_NOT_LAW[regime]
        for _ in range(repeat):
            taxable, tax, cess, total = _core(p, salary + interest)
    return {
        "pack_id": PACK_ID, "pack_version": PACK_VERSION, "status": "CALCULATED_UNAPPROVED",
        "results": {"taxable_income": _fmt(taxable), "tax_before_cess": _fmt(tax),
                    "cess": _fmt(cess), "total_tax": _fmt(total)},
        "workings": [{"step": "gross", "value": _fmt(salary + interest)},
                     {"step": "taxable_rounded", "value": _fmt(taxable)}],
        "warnings": [], "scope_blocked": [],
    }
