"""Generate/verify stdlib CycloneDX 1.5 SBOM from integration/dependency_policy.json (WP E07)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
INT_DIR = TOOLS_DIR.parent
REPO_ROOT = INT_DIR.parent
POLICY_PATH = INT_DIR / "dependency_policy.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "security" / "SBOM.cdx.json"


def build_sbom(policy: dict) -> dict:
    components = []
    for pkg in sorted(policy.get("approved_packages") or [], key=lambda x: (str(x.get("ecosystem")), str(x.get("name")))):
        entry = {
            "type": "library",
            "name": str(pkg["name"]),
            "version": str(pkg["version"]),
            "licenses": [{"license": {"id": str(pkg["license"])}}],
            "properties": [
                {"name": "ecosystem", "value": str(pkg["ecosystem"])},
                {"name": "component", "value": str(pkg.get("component", ""))},
                {"name": "adr", "value": str(pkg.get("adr", ""))},
            ],
        }
        if pkg.get("sha256"):
            entry["hashes"] = [{"alg": "SHA-256", "content": str(pkg["sha256"])}]
        components.append(entry)
    policy_sha = hashlib.sha256(json.dumps(policy, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": "taxdesk-monorepo-draft",
                "version": "draft-unapproved",
            },
            "properties": [
                {"name": "policy_sha256", "sha256": policy_sha},
                {"name": "third_party_core_packages", "value": "0"},
            ],
        },
        "components": components,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    expected = json.dumps(build_sbom(policy), indent=2, ensure_ascii=True) + "\n"
    if args.check:
        if not args.out.is_file() or args.out.read_text(encoding="utf-8") != expected:
            print(f"SBOM mismatch or missing: {args.out}")
            return 1
        print(f"SBOM OK: {args.out.name} ({len(policy.get('approved_packages') or [])} approved packages)")
        return 0
    args.out.write_text(expected, encoding="utf-8", newline="\n")
    print(f"WROTE SBOM: {args.out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
