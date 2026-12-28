"""DAG-based Complex Case Decomposition, Incremental Memoization & Node-Trace Orchestrator (Phases C & E).

Decomposes a tax return into 15 explicit topological nodes with:
  - Cycle detection (Kahn's topological sort -> CircularDependencyError)
  - Selective execution (skips absent optional heads cleanly)
  - Tenant-scoped content-addressed LRU node cache (zero cross-tenant leakage; upstream edits
    invalidate all truly dependent downstream nodes while preserving unrelated head nodes)
  - Fault isolation (node failure never emits a partial approved result)
  - First-diverging-node localization when Path A (C++20) and Path B (Python) disagree
"""
from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass
import hashlib
import json
import threading
import time
from typing import Any, Callable

from .engine_pool import CppEngineRegistry
from .loss_ledger import LossLedger
from .py_verifier_v2 import EXTENDED_VERIFIED_FIELDS, compute_independent_py_v2
from .rule_registry import RuleRegistry
from .tds_recon import reconcile_tax_credits
from .verifier import cross_verify_return

ENGINE_VERSION = "autoca-dag-v1"
MAX_CACHE_ENTRIES = 4096


class CircularDependencyError(ValueError):
    """Raised when a computation dependency graph contains a cycle."""


@dataclass(frozen=True)
class DagNodeSpec:
    node_id: str
    deps: tuple[str, ...]
    optional: bool = False
    stage_fields: tuple[str, ...] = ()


DEFAULT_GRAPH: tuple[DagNodeSpec, ...] = (
    DagNodeSpec("identity_period", ()),
    DagNodeSpec("salary_head", ("identity_period",), optional=True),
    DagNodeSpec("house_property_head", ("identity_period",), optional=True),
    DagNodeSpec("business_presumptive_head", ("identity_period",), optional=True, stage_fields=("biz_44ad", "biz_44ada")),
    DagNodeSpec("capital_gains_head", ("identity_period",), optional=True, stage_fields=("cg_ltcg_112a_taxable", "cg_vda_115bbh")),
    DagNodeSpec("other_sources_head", ("identity_period",), optional=True),
    DagNodeSpec("loss_ledger_node", ("house_property_head", "business_presumptive_head", "capital_gains_head"), optional=True),
    DagNodeSpec("gti_aggregation", ("salary_head", "house_property_head", "business_presumptive_head", "capital_gains_head", "other_sources_head", "loss_ledger_node"), stage_fields=("gross_total_income",)),
    DagNodeSpec("chapter_via_deductions", ("identity_period", "gti_aggregation"), stage_fields=("chapter_via_deductions",)),
    DagNodeSpec("taxable_income_288a", ("gti_aggregation", "chapter_via_deductions"), stage_fields=("total_income_rounded",)),
    DagNodeSpec("slab_and_special_tax", ("taxable_income_288a", "capital_gains_head"), stage_fields=("slab_tax", "special_rate_tax")),
    DagNodeSpec("rebate_surcharge_cess", ("slab_and_special_tax", "taxable_income_288a"), stage_fields=("rebate_87a", "marginal_relief_87a", "surcharge", "cess", "total_tax")),
    DagNodeSpec("tds_credit_reconcile", ("identity_period",), optional=True),
    DagNodeSpec("dual_engine_verify", ("rebate_surcharge_cess", "tds_credit_reconcile")),
    DagNodeSpec("result_classification", ("dual_engine_verify",)),
)


def topological_order(nodes: tuple[DagNodeSpec, ...]) -> list[DagNodeSpec]:
    """Kahn's topological sort with deterministic tie-breaking and strict cycle detection."""
    by_id = {n.node_id: n for n in nodes}
    if len(by_id) != len(nodes):
        raise ValueError("Duplicate node_id in computation graph")
    indeg: dict[str, int] = {}
    children: dict[str, list[str]] = {n.node_id: [] for n in nodes}
    for n in nodes:
        for d in n.deps:
            if d not in by_id:
                raise ValueError(f"Node {n.node_id!r} references unknown dependency {d!r}")
            children[d].append(n.node_id)
        indeg[n.node_id] = len(n.deps)

    ready = deque(sorted(nid for nid, deg in indeg.items() if deg == 0))
    ordered: list[DagNodeSpec] = []
    while ready:
        cur = ready.popleft()
        ordered.append(by_id[cur])
        for ch in sorted(children[cur]):
            indeg[ch] -= 1
            if indeg[ch] == 0:
                ready.append(ch)
    if len(ordered) != len(nodes):
        cycle_nodes = sorted(nid for nid, deg in indeg.items() if deg > 0)
        raise CircularDependencyError(f"Circular dependency detected among nodes: {cycle_nodes}")
    return ordered


def _sha(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class DagNodeCache:
    """Thread-safe bounded LRU memoization strictly partitioned by tenant_scope, ruleset SHA, engine version."""

    def __init__(self, max_entries: int = MAX_CACHE_ENTRIES) -> None:
        self._max = max(16, int(max_entries))
        self._lock = threading.Lock()
        self._store: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def make_key(
        self,
        *,
        tenant_scope: str,
        period: str,
        ruleset_sha256: str,
        node_id: str,
        slice_sha256: str,
        upstream_hashes: dict[str, str],
    ) -> str:
        if not tenant_scope:
            raise ValueError("tenant_scope is required for cache isolation")
        return _sha({
            "t": tenant_scope,
            "p": period,
            "r": ruleset_sha256,
            "e": ENGINE_VERSION,
            "n": node_id,
            "s": slice_sha256,
            "u": upstream_hashes,
        })

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            val = self._store.get(key)
            if val is None:
                self.misses += 1
                return None
            self._store.move_to_end(key)
            self.hits += 1
            return val

    def put(self, key: str, value: dict[str, Any]) -> None:
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = value
            while len(self._store) > self._max:
                self._store.popitem(last=False)


def locate_first_diverging_node(discrepancies: list[dict[str, str]]) -> str | None:
    """Map field-level cross-engine discrepancies to the earliest responsible DAG stage."""
    if not discrepancies:
        return None
    bad_fields = {d["field"].split(".", 1)[-1] for d in discrepancies}
    for node in topological_order(DEFAULT_GRAPH):
        if any(f in bad_fields for f in node.stage_fields):
            return node.node_id
    return "result_classification"


class TaxDagOrchestrator:
    """Dependency-aware tax computation orchestrator with incremental caching & fault isolation."""

    def __init__(
        self,
        registry: CppEngineRegistry,
        *,
        rule_registry: RuleRegistry | None = None,
        cache: DagNodeCache | None = None,
        graph: tuple[DagNodeSpec, ...] = DEFAULT_GRAPH,
    ) -> None:
        self.registry = registry
        self.rules = rule_registry or RuleRegistry()
        self.cache = cache or DagNodeCache()
        self.ordered_nodes = topological_order(graph)

    def _node_input_slice(
        self,
        node_id: str,
        req: dict[str, Any],
        period: str,
        income_date: str | None,
        loss_ledger_lots: list[dict[str, Any]] | None = None,
    ) -> Any:
        if node_id == "identity_period":
            return {"period": period, "income_date": income_date, "taxpayer": req.get("taxpayer"), "regime": req.get("regime"), "screening": req.get("screening")}
        if node_id == "salary_head":
            return req.get("employers") or []
        if node_id == "house_property_head":
            return req.get("house_properties") or []
        if node_id == "business_presumptive_head":
            return req.get("business") or {}
        if node_id == "capital_gains_head":
            return req.get("capital_gains") or {}
        if node_id == "other_sources_head":
            return req.get("other_sources") or {}
        if node_id == "loss_ledger_node":
            return {
                "brought_forward_losses": req.get("brought_forward_losses") or {},
                "loss_ledger_lots": loss_ledger_lots or [],
                "filing_type": (req.get("filing") or {}).get("return_type", "ORIGINAL"),
                "regime": req.get("regime", "NEW"),
            }
        if node_id == "chapter_via_deductions":
            return req.get("deductions") or {}
        if node_id == "tds_credit_reconcile":
            return {"credits": req.get("credits") or {}, "tds_recon_input": req.get("tds_recon_input")}
        return {"active": True}

    def _node_is_active(
        self,
        node_id: str,
        req: dict[str, Any],
        loss_ledger_lots: list[dict[str, Any]] | None = None,
    ) -> bool:
        if node_id == "salary_head":
            return bool(req.get("employers"))
        if node_id == "house_property_head":
            return bool(req.get("house_properties"))
        if node_id == "business_presumptive_head":
            b = req.get("business") or {}
            return any(str(v) not in ("", "0", "0.00", "None", "False") for v in b.values()) if isinstance(b, dict) else False
        if node_id == "capital_gains_head":
            c = req.get("capital_gains") or {}
            return any(bool(v) and str(v) not in ("0", "0.00", "False") for v in c.values()) if isinstance(c, dict) else False
        if node_id == "other_sources_head":
            o = req.get("other_sources") or {}
            return any(str(v) not in ("", "0", "0.00", "None", "False") for v in o.values()) if isinstance(o, dict) else False
        if node_id == "loss_ledger_node":
            if loss_ledger_lots:
                return True
            bf = req.get("brought_forward_losses") or {}
            return any(str(v) not in ("", "0", "0.00", "None", "True", "False") for v in bf.values()) if isinstance(bf, dict) else False
        if node_id == "tds_credit_reconcile":
            return bool(req.get("tds_recon_input") or req.get("credits"))
        return True

    @staticmethod
    def _simulate_loss_ledger_plan(
        lots: list[dict[str, Any]],
        req: dict[str, Any],
        period: str,
    ) -> dict[str, Any]:
        """Read-only FIFO-by-expiry statutory LossLedger evaluation (never mutates persisted DB rows)."""
        from decimal import Decimal, InvalidOperation

        ledger = LossLedger()
        is_belated = str((req.get("filing") or {}).get("return_type") or "ORIGINAL").upper() == "BELATED"
        for idx, row in enumerate(lots[:200]):
            if not isinstance(row, dict):
                raise ValueError("Each loss_ledger_lots entry must be a JSON object")
            amt = row.get("remaining") if row.get("remaining") not in (None, "") else row.get("amount")
            if amt in (None, ""):
                amt = row.get("original")
            filed_ok = bool(row.get("filed_within_due_date", True))
            if not isinstance(row.get("filed_within_due_date", True), bool):
                raise ValueError("loss_ledger_lots.filed_within_due_date must be boolean")
            ledger.register_loss(
                lot_id=str(row.get("lot_id") or f"lot_{idx + 1}"),
                origin_fy=str(row.get("origin_fy") or "FY2024-25"),
                loss_type=str(row.get("loss_type") or ""),
                amount=amt,
                filed_within_due_date=filed_ok,
            )

        def _pos_str(val: Any) -> str:
            if val in (None, ""):
                return "0.00"
            if isinstance(val, bool):
                raise ValueError(f"Boolean is not a valid monetary value: {val!r}")
            try:
                d = Decimal(str(val).replace(",", "").strip())
            except (InvalidOperation, ValueError) as exc:
                raise ValueError(f"Invalid decimal amount: {val!r}") from exc
            if not d.is_finite():
                raise ValueError(f"Non-finite decimal amount rejected: {val!r}")
            return f"{max(Decimal('0.00'), d):.2f}"

        cg = req.get("capital_gains") if isinstance(req.get("capital_gains"), dict) else {}
        biz = req.get("business") if isinstance(req.get("business"), dict) else {}
        # Estimate available positive heads from request (for preview only; engine enforces exact set-off)
        stcg_avail = max(Decimal("0.00"), Decimal(_pos_str(cg.get("stcg_normal"))) + Decimal(_pos_str(cg.get("stcg_111a"))))
        ltcg_avail = max(Decimal("0.00"), Decimal(_pos_str(cg.get("ltcg_112a"))) + Decimal(_pos_str(cg.get("ltcg_112_no_index"))))
        biz_avail = max(
            Decimal("0.00"),
            Decimal(_pos_str(biz.get("ad_declared_profit")))
            + Decimal(_pos_str(biz.get("ada_declared_profit")))
            + Decimal(_pos_str(biz.get("regular_net_profit")))
            + Decimal(_pos_str(biz.get("fno_net_profit"))),
        )
        spec_avail = Decimal(_pos_str(biz.get("speculative_net_profit")))
        regime_pref = str(req.get("regime") or "NEW").upper()
        eval_regime = "OLD" if regime_pref == "OLD" else "NEW"

        plans = [
            ledger.apply_setoff(claim_id="dag_biz", target_fy=period, target_head="BUSINESS_NON_SPEC", available_gain=f"{biz_avail:.2f}", regime=eval_regime),
            ledger.apply_setoff(claim_id="dag_spec", target_fy=period, target_head="SPECULATIVE", available_gain=f"{spec_avail:.2f}", regime=eval_regime),
            ledger.apply_setoff(claim_id="dag_stcg", target_fy=period, target_head="STCG", available_gain=f"{stcg_avail:.2f}", regime=eval_regime),
            ledger.apply_setoff(claim_id="dag_ltcg", target_fy=period, target_head="LTCG", available_gain=f"{ltcg_avail:.2f}", regime=eval_regime),
        ]
        snap = ledger.snapshot()
        blocked = [b for p in plans for b in p["blocked"]]
        total_used = sum((Decimal(p["total_utilized"]) for p in plans), Decimal("0.00"))
        return {
            "mode": "READ_ONLY_HYDRATED_PREVIEW",
            "lots_loaded": snap["lot_count"],
            "ledger_sha256": snap["ledger_sha256"],
            "evaluated_regime": eval_regime,
            "filing_belated_warning": is_belated,
            "total_utilized_preview": f"{total_used:.2f}",
            "by_head": plans,
            "blocked_lots": blocked,
            "claims": {"db_mutated": False, "approved": False},
        }

    def execute(
        self,
        req: dict[str, Any],
        *,
        tenant_scope: str,
        period: str | None = None,
        income_date: str | None = None,
        return_input_v1: dict[str, Any] | None = None,
        loss_ledger_lots: list[dict[str, Any]] | None = None,
        node_hooks: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        """Execute DAG cleanly with caching, selective execution, fault isolation & dual-engine tracing."""
        t0 = time.perf_counter_ns()
        if not isinstance(tenant_scope, str) or not tenant_scope.strip():
            raise ValueError("tenant_scope is required for tenant-isolated orchestration")

        ruleset = self.rules.resolve_for_period(period or req.get("period"), income_date=income_date)
        node_trace: list[dict[str, Any]] = []
        node_hashes: dict[str, str] = {}
        node_outputs: dict[str, dict[str, Any]] = {}
        cache_hits = 0
        cache_misses = 0
        skipped_count = 0
        tds_recon_report: dict[str, Any] | None = None
        loss_ledger_plan: dict[str, Any] | None = None
        verify_bundle: dict[str, Any] | None = None

        try:
            for spec in self.ordered_nodes:
                nid = spec.node_id
                if spec.optional and not self._node_is_active(nid, req, loss_ledger_lots=loss_ledger_lots):
                    skipped_count += 1
                    nh = _sha({"nid": nid, "status": "SKIPPED_NOT_APPLICABLE"})
                    node_hashes[nid] = nh
                    node_trace.append({"node_id": nid, "status": "SKIPPED_NOT_APPLICABLE", "cache_hit": False, "hash": nh[:16]})
                    continue

                slice_obj = self._node_input_slice(nid, req, ruleset.period, income_date, loss_ledger_lots=loss_ledger_lots)
                slice_sha = _sha(slice_obj)
                up_hashes = {d: node_hashes[d] for d in spec.deps}
                ck = self.cache.make_key(
                    tenant_scope=tenant_scope,
                    period=ruleset.period,
                    ruleset_sha256=ruleset.ruleset_sha256,
                    node_id=nid,
                    slice_sha256=slice_sha,
                    upstream_hashes=up_hashes,
                )

                cached = None if (node_hooks and nid in node_hooks) else self.cache.get(ck)
                if cached is not None:
                    cache_hits += 1
                    node_outputs[nid] = cached
                    node_hashes[nid] = ck
                    if nid == "loss_ledger_node" and "plan" in cached:
                        loss_ledger_plan = cached["plan"]
                    if nid == "tds_credit_reconcile" and "recon" in cached:
                        tds_recon_report = cached["recon"]
                    if nid == "dual_engine_verify" and "bundle" in cached:
                        verify_bundle = cached["bundle"]
                    node_trace.append({"node_id": nid, "status": "CACHE_HIT", "cache_hit": True, "hash": ck[:16]})
                    continue

                cache_misses += 1
                if node_hooks and nid in node_hooks:
                    out_obj = node_hooks[nid](req)
                elif nid == "identity_period":
                    out_obj = {"ruleset": ruleset.metadata()}
                elif nid == "loss_ledger_node":
                    if loss_ledger_lots:
                        plan = self._simulate_loss_ledger_plan(loss_ledger_lots, req, ruleset.period)
                        loss_ledger_plan = plan
                        out_obj = {"status": "HYDRATED", "plan": plan}
                    else:
                        out_obj = {"status": "REQUEST_BF_ONLY", "slice_sha256": slice_sha[:16]}
                elif nid == "tds_credit_reconcile":
                    tr_in = req.get("tds_recon_input")
                    if isinstance(tr_in, dict):
                        recon = reconcile_tax_credits(
                            taxpayer_pan=str(tr_in.get("taxpayer_pan") or ""),
                            period=ruleset.period,
                            claimed_records=tr_in.get("claimed_records") or [],
                            authoritative_records=tr_in.get("authoritative_records") or [],
                        )
                        tds_recon_report = recon
                        out_obj = {"status": recon["overall_status"], "recon": recon}
                    else:
                        out_obj = {"status": "AGGREGATE_CREDITS_ONLY"}
                elif nid == "dual_engine_verify":
                    verify_bundle = cross_verify_return(
                        req,
                        self.registry,
                        return_input_v1=return_input_v1,
                        period=ruleset.period,
                    )
                    out_obj = {"bundle": verify_bundle}
                elif nid == "result_classification":
                    assert verify_bundle is not None
                    ver = verify_bundle.get("verification") or {}
                    first_div = locate_first_diverging_node(ver.get("discrepancies") or [])
                    case_state = verify_bundle["case_state"]
                    if tds_recon_report and tds_recon_report["overall_status"] != "RECONCILED_CLEAN" and case_state == "VERIFIED_AUTOMATED":
                        case_state = "CA_REVIEW_REQUIRED"
                    out_obj = {"case_state": case_state, "first_diverging_node": first_div}
                else:
                    # Head / intermediate unit fingerprint node (full exact math verified cleanly via dual_engine_verify)
                    out_obj = {"status": "COMPUTED", "slice_sha256": slice_sha[:16], "node_id": nid}

                self.cache.put(ck, out_obj)
                node_outputs[nid] = out_obj
                node_hashes[nid] = ck
                node_trace.append({"node_id": nid, "status": "EXECUTED", "cache_hit": False, "hash": ck[:16]})
        except Exception as exc:
            elapsed_us = (time.perf_counter_ns() - t0) // 1000
            return {
                "ok": False,
                "case_state": "BLOCKED",
                "ruleset": ruleset.metadata(),
                "error": {"code": "DAG_NODE_FAILURE", "type": type(exc).__name__},
                "node_trace": node_trace,
                "elapsed_us": elapsed_us,
                "claims": {
                    "approved": False,
                    "ca_reviewed": False,
                    "independent_ca_approved": False,
                    "filing_ready": False,
                    "production_ready": False,
                },
            }

        assert verify_bundle is not None
        final_cls = node_outputs["result_classification"]
        elapsed_us = (time.perf_counter_ns() - t0) // 1000
        return {
            "ok": final_cls["case_state"] != "VERIFICATION_FAILED" and bool(verify_bundle.get("ok")),
            "case_state": final_cls["case_state"],
            "first_diverging_node": final_cls["first_diverging_node"],
            "ruleset": ruleset.metadata(),
            "elapsed_us": elapsed_us,
            "dag_stats": {
                "nodes_total": len(self.ordered_nodes),
                "cache_hits": cache_hits,
                "cache_misses": cache_misses,
                "skipped_optional": skipped_count,
            },
            "node_trace": node_trace,
            "loss_ledger_plan": loss_ledger_plan,
            "tds_reconciliation": tds_recon_report,
            "verification": verify_bundle["verification"],
            "escalation": verify_bundle["escalation"],
            "engine_result": verify_bundle.get("engine_result"),
            "claims": verify_bundle["claims"],
        }


__all__ = [
    "CircularDependencyError",
    "DEFAULT_GRAPH",
    "DagNodeCache",
    "DagNodeSpec",
    "ENGINE_VERSION",
    "EXTENDED_VERIFIED_FIELDS",
    "TaxDagOrchestrator",
    "compute_independent_py_v2",
    "locate_first_diverging_node",
    "topological_order",
]
