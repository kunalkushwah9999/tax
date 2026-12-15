"""Manifest-pinned ADR-012 TaxDesk engine orchestrator (Python stdlib only)."""
from __future__ import annotations

from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
CONFIG_PATH = ENGINE_DIR / "config.json"


def load_config(config_path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load engine orchestrator configuration."""
    return json.loads(config_path.read_text(encoding="utf-8"), parse_float=Decimal)


def _load_mod(mod_name: str, file_path: Path) -> Any:
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(mod_name, file_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


class ManifestVerificationError(RuntimeError):
    """Raised when live rulepack/contract manifests fail integrity verification."""

    def __init__(self, code: str, errors: list[dict[str, str]]) -> None:
        super().__init__(f"{code}: {errors}")
        self.code = code
        self.errors = errors


class Orchestrator:
    """Startup-pinned pipeline orchestrator wrapping ASSEMBLER_FY2526 + PACK_MANIFEST_V1."""

    def __init__(self, repo_root: Path = REPO_ROOT, config: dict[str, Any] | None = None) -> None:
        self.repo_root = repo_root.resolve()
        self.cfg = load_config() if config is None else config
        self.pm_mod = _load_mod(
            "taxdesk_eng_pack_manifest",
            self.repo_root / "rulepacks" / "_contracts" / "PACK_MANIFEST_V1" / "reference_model.py",
        )
        self.asm_mod = _load_mod(
            "taxdesk_eng_assembler",
            self.repo_root / self.cfg["assembler_dir"] / "reference_model.py",
        )
        self.mm_mod = _load_mod(
            "taxdesk_eng_make_manifest",
            self.repo_root / "integration" / "make_manifest.py",
        )
        self.manifest_doc, self.assembler_sha256 = self.verify_and_build_manifest()
        # Pre-load all 11 pipeline/contract modules at startup so the first COMPUTE skips lazy-import delay
        self.asm_mod._mods()

    def verify_and_build_manifest(self) -> tuple[dict[str, Any], str]:
        """Build PACK_MANIFEST_V1 document from disk and verify every file/digest/claim fail-closed."""
        contracts = [
            self.pm_mod.build_entry_from_dir(self.repo_root, rel_dir)
            for rel_dir in self.cfg["contracts"]
        ]
        pipeline = [
            self.pm_mod.build_entry_from_dir(
                self.repo_root,
                item["dir"],
                stage=item["stage"],
                order_index=item["order_index"],
                entrypoint_module="reference_model.py",
                entrypoint_fn=item["fn"],
                contract_version=item["contract_ver"],
            )
            for item in self.cfg["pipeline"]
        ]
        doc: dict[str, Any] = {
            "manifest_version": "1.0",
            "period": self.cfg["period"],
            "assessment_year": self.cfg["assessment_year"],
            "status": "DRAFT_UNAPPROVED",
            "claims": {k: False for k in self.pm_mod.CLAIMS_KEYS},
            "contracts": contracts,
            "pipeline": pipeline,
            "bundle_sha256": "",
        }
        doc["bundle_sha256"] = self.pm_mod.compute_bundle_sha256(doc)
        ok, errors = self.pm_mod.verify_repo_bindings(doc, self.repo_root)
        if not ok:
            raise ManifestVerificationError("MANIFEST_MISMATCH", errors)

        # Verify file-level MANIFEST.sha256 on ASSEMBLER_FY2526 and each pinned directory
        all_dirs = list(self.cfg["contracts"]) + [p["dir"] for p in self.cfg["pipeline"]] + [self.cfg["assembler_dir"]]
        for rel_dir in all_dirs:
            target = self.repo_root / rel_dir
            mpath = target / "MANIFEST.sha256"
            lines = mpath.read_text(encoding="utf-8").splitlines()
            if not lines:
                raise ManifestVerificationError("MANIFEST_CHECK_FAILED", [{"code": "MANIFEST_MISMATCH", "path": rel_dir, "message": "Empty manifest"}])
            # Standard 2-column "<sha256>  <rel_to_pack>" dirs use strict check_manifest (verifies missing/unlisted/tampered)
            first_parts = lines[0].split("  ")
            if len(first_parts) == 2 and not first_parts[1].startswith("contrib/"):
                chk_ok, _cnt, issues = self.mm_mod.check_manifest(target)
                if not chk_ok:
                    raise ManifestVerificationError(
                        "MANIFEST_CHECK_FAILED",
                        [{"code": "MANIFEST_MISMATCH", "path": rel_dir, "message": "; ".join(issues[:5])}],
                    )
            else:
                # Support frozen legacy formats: ICI_0_1 ("<sha> <rel>") and SETOFF/DEDVIA ("<sha> [ ]<size> [ ]<repo_rel>")
                for ln in lines:
                    tokens = ln.split()
                    if len(tokens) not in (2, 3) or len(tokens[0]) != 64:
                        raise ManifestVerificationError("MANIFEST_CHECK_FAILED", [{"code": "MANIFEST_MISMATCH", "path": rel_dir, "message": f"Malformed manifest line: {ln}"}])
                    fpath = (self.repo_root / tokens[-1]) if len(tokens) == 3 else (target / tokens[-1])
                    if not fpath.is_file() or hashlib.sha256(fpath.read_bytes()).hexdigest() != tokens[0]:
                        raise ManifestVerificationError("MANIFEST_CHECK_FAILED", [{"code": "MANIFEST_MISMATCH", "path": rel_dir, "message": f"Manifest digest mismatch: {tokens[-1]}"}])

        asm_manifest = self.repo_root / self.cfg["assembler_dir"] / "MANIFEST.sha256"
        asm_sha = hashlib.sha256(asm_manifest.read_bytes()).hexdigest()
        return doc, asm_sha

    @property
    def bundle_sha256(self) -> str:
        """Combined immutable bundle digest pinning contracts + pipeline + assembler."""
        payload = f"{self.manifest_doc['bundle_sha256']}:{self.assembler_sha256}".encode("ascii")
        return hashlib.sha256(payload).hexdigest()

    @property
    def pack_ref_list(self) -> list[dict[str, str]]:
        """OpenAPI PackRef entries for ENGINE_PROTOCOL_V1 responses."""
        return self.pm_mod.to_openapi_pack_manifest(self.manifest_doc)

    def compute(
        self,
        payload: Any,
        *,
        openapi: bool = False,
        run_id: str | None = None,
        include_workings: bool = True,
    ) -> dict[str, Any]:
        """Run ASSEMBLER_FY2526 cleanly against RETURN_INPUT_V1 or ICI payload."""
        t0 = time.monotonic()
        res = self.asm_mod.run_json(payload) if isinstance(payload, (str, bytes)) else self.asm_mod.run(payload)
        elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))  # not money
        if res.get("status") == "INPUT_REJECTED":
            return res
        if not include_workings and "workings" in res:
            res["workings"] = []
        if openapi:
            return self.asm_mod.to_openapi_envelope(res, run_id=run_id, duration_ms=elapsed_ms)
        return res
