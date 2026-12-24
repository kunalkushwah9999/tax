"""Fail-closed Slice 1 public launch gate checker (zero external deps, read-only).

Verifies that placeholder grievance contacts, DRAFT_NOT_LAUNCHED Terms, unreviewed DPDP
privacy documents, DRAFT_TRANSLATION Hindi copy, unapproved 0/30 & 0/12 cases, and
unconfigured cloud KMS cannot silently pass a launch-readiness check.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def evaluate_launch_gates(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Inspect repo files read-only and emit structured launch-blocker findings."""
    blockers: list[dict[str, str]] = []

    def _add(code: str, path: str, message: str) -> None:
        blockers.append({"code": code, "path": path, "message": message})

    # 1. Store complaint email & Terms status
    store_py = repo_root / "integration" / "platform" / "store.py"
    if store_py.is_file():
        st = store_py.read_text(encoding="utf-8", errors="replace")
        for m in re.findall(r'COMPLAINT_EMAIL_PLACEHOLDER\s*=\s*"([^"]+)"', st):
            if m.lower().endswith(".invalid") or "placeholder" in m.lower():
                _add("PLACEHOLDER_GRIEVANCE_EMAIL", "integration/platform/store.py", f"Complaint email {m!r} is a placeholder.")
        if '"terms_status": "DRAFT_NOT_LAUNCHED"' in st:
            _add("DRAFT_TERMS_NOT_LAUNCHED", "integration/platform/store.py", "Terms & Conditions status is DRAFT_NOT_LAUNCHED.")

    # 2. Web UI & Hindi legal translation status
    web_html = repo_root / "web" / "index.html"
    if web_html.is_file():
        wt = web_html.read_text(encoding="utf-8", errors="replace")
        if "DRAFT_NOT_LAUNCHED" in wt:
            _add("WEB_DRAFT_TERMS_BANNER", "web/index.html", "Web UI still discloses DRAFT_NOT_LAUNCHED Terms.")
        for em in sorted(set(EMAIL_RE.findall(wt))):
            if em.lower().endswith(".invalid") or "placeholder" in em.lower():
                _add("WEB_PLACEHOLDER_CONTACT", "web/index.html", f"Web UI exposes placeholder email {em!r}.")

    hi_json = repo_root / "web" / "messages" / "hi.json"
    if hi_json.is_file():
        try:
            hi = json.loads(hi_json.read_text(encoding="utf-8"))
            if (hi.get("meta") or {}).get("status") != "REVIEWED_FINAL":
                _add("HINDI_DRAFT_TRANSLATION", "web/messages/hi.json", f"hi.json meta.status is {(hi.get('meta') or {}).get('status')!r} (needs legal/linguistic review).")
        except json.JSONDecodeError as exc:
            _add("HINDI_JSON_INVALID", "web/messages/hi.json", str(exc))

    # 3. Privacy / DPDP docs & retention params
    priv_dir = repo_root / "docs" / "privacy"
    if priv_dir.is_dir():
        for md_name in ("PRIVACY_NOTICE.md", "CONSENT_AND_RIGHTS.md", "BREACH_RESPONSE.md", "RETENTION_POLICY.md"):
            mp = priv_dir / md_name
            if not mp.is_file():
                _add("MISSING_PRIVACY_DOC", f"docs/privacy/{md_name}", "Required DPDP privacy document missing.")
                continue
            txt = mp.read_text(encoding="utf-8", errors="replace")
            if "DRAFT - needs lawyer review" in txt or "NEEDS_VERIFICATION" in txt:
                _add("PRIVACY_LAWYER_REVIEW_PENDING", f"docs/privacy/{md_name}", "Document carries draft / needs lawyer review marker.")
            for em in sorted(set(EMAIL_RE.findall(txt))):
                if em.lower().endswith(".invalid") or "placeholder" in em.lower():
                    _add("PRIVACY_PLACEHOLDER_CONTACT", f"docs/privacy/{md_name}", f"Placeholder contact {em!r} must be replaced with named Grievance Officer.")
        rp = priv_dir / "retention_params.json"
        if rp.is_file():
            rdoc = json.loads(rp.read_text(encoding="utf-8"))
            if rdoc.get("status") == "DRAFT_NEEDS_LAWYER_REVIEW":
                _add("RETENTION_LAWYER_REVIEW_PENDING", "docs/privacy/retention_params.json", "Retention schedule pending legal review.")

    # 4. Independent CA sign-off counts (30 golden + 12 ITR)
    g_path = repo_root / "taxdesk" / "golden_cases_v0.json"
    if g_path.is_file():
        gd = json.loads(g_path.read_text(encoding="utf-8"))
        if int(gd.get("approved_case_count", 0)) < int(gd.get("case_count", 30)):
            _add("GOLDEN_CA_SIGNOFF_PENDING", "taxdesk/golden_cases_v0.json", f"{gd.get('approved_case_count', 0)}/{gd.get('case_count', 30)} golden cases approved.")
    i_path = repo_root / "taxdesk" / "itr_forms" / "reviewer_cases_v1.json"
    if i_path.is_file():
        id_ = json.loads(i_path.read_text(encoding="utf-8"))
        if int(id_.get("approved_case_count", 0)) < int(id_.get("case_count", 12)):
            _add("ITR_CA_SIGNOFF_PENDING", "taxdesk/itr_forms/reviewer_cases_v1.json", f"{id_.get('approved_case_count', 0)}/{id_.get('case_count', 12)} ITR cases approved.")

    # 5. Cloud KMS check (fail-closed if stubbed/unconfigured)
    kms_py = repo_root / "autoca" / "backend" / "kms_envelope.py"
    if kms_py.is_file():
        kt = kms_py.read_text(encoding="utf-8", errors="replace")
        if '"cloud_kms_configured": False' in kt:
            _add("CLOUD_KMS_UNCONFIGURED", "autoca/backend/kms_envelope.py", "Cloud KMS adapter is unconfigured on localhost.")

    return {
        "launch_ready": len(blockers) == 0,
        "status": "LAUNCH_READY" if not blockers else "LAUNCH_BLOCKED",
        "blocker_count": len(blockers),
        "blockers": blockers,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fail-closed Slice 1 public launch gate checker.")
    ap.add_argument("--repo", type=Path, default=REPO_ROOT)
    args = ap.parse_args(argv)
    rep = evaluate_launch_gates(args.repo)
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep["launch_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
