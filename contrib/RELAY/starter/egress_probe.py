"""Egress probe: looks for sensitive data in every response of a RUNNING server.

Starter tool for WP C17 (rules P1 to P12 of contrib/RELAY/MASTER_PROMPT.md, section 5.9).
Synthetic data only. Python standard library only. Nothing is written to disk.

Usage, from the repository root (two windows):
    python autoca/backend/server.py --port 8895
    python contrib/RELAY/starter/egress_probe.py http://127.0.0.1:8895
Optional: --extra-get /api/v2/some/path   (repeat it) to probe more read-only routes.
Exit code: 0 = no finding, 1 = at least one finding, 2 = the server could not be used.

What it does: registers a synthetic user, creates a synthetic client with a planted PAN, computes and saves a
return that carries a planted bank account number and IFSC, then reads the usual list and export routes. Every
response (body, headers, Set-Cookie) is searched for the planted values and for sensitive-looking patterns.
It is a starter: C17 extends the route list, adds the reveal route (P4), and turns this into a permanent test.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.request

PAN = "ABCDE1234F"  # placeholder PAN that the repository allows
EMAIL = "probe.user@example.invalid"
PASSWORD = "Synthetic-Pass-1234!"
BANK = "".join(["9000", "0000", "1234", "56"])  # 14 digits, synthetic
IFSC = "".join(["SBIN", "0", "001234"])

FULL_PAN_RX = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
MASKED_PAN_RX = re.compile(r"\b[A-Z0-9*]{10}\b")
KEYED_DIGITS_RX = re.compile(r'"([A-Za-z_]+)"\s*:\s*"?([0-9]{9,18})\b')  # amounts in paise are long digit runs too, so look at the key
SENSITIVE_KEY_RX = re.compile(r"acc|bank|aadh|phone|mobile|uid", re.I)
TOKEN_KEY_RX = re.compile(r'"(access_token|refresh_token|id_token|session_id|password_hash|salt|dek|kms_key)"\s*:')
INTERNAL_KEY_RX = re.compile(r'"(tenant_id|password_hash|salt|dek)"\s*:')


class Probe:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.cookies = {}
        self.log = []  # (label, status, body, headers, set_cookies)
        self.findings = []

    def call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        req.add_header("X-Requested-With", "egress-probe")
        if self.cookies:
            req.add_header("Cookie", "; ".join("%s=%s" % kv for kv in self.cookies.items()))
        label = "%s %s" % (method, path)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                status, text, headers = resp.status, resp.read().decode("utf-8", "replace"), resp.headers
        except urllib.error.HTTPError as exc:
            status, text, headers = exc.code, exc.read().decode("utf-8", "replace"), exc.headers
        set_cookies = headers.get_all("Set-Cookie") or []
        for raw in set_cookies:
            pair = raw.split(";", 1)[0]
            if "=" in pair:
                name, value = pair.split("=", 1)
                self.cookies[name.strip()] = value.strip()
        self.log.append((label, status, text, dict(headers.items()), set_cookies))
        return status, text

    def find(self, rule, label, what):
        self.findings.append((rule, label, what))


def as_json(text):
    try:
        return json.loads(text)
    except ValueError:
        return {}


def exercise(pr, extra_gets):
    st, txt = pr.call("POST", "/api/v2/auth/register", {"email": EMAIL, "password": PASSWORD, "display_name": "Probe User"})
    if st >= 500:
        return False
    pr.call("POST", "/api/v2/auth/login", {"email": EMAIL, "password": PASSWORD})
    pr.call("GET", "/api/v2/auth/me")
    st, txt = pr.call("POST", "/api/v2/clients", {"display_name": "Test Client", "pan": PAN, "category": "SALARIED"})
    client_id = (as_json(txt).get("client") or {}).get("id")
    pr.call("GET", "/api/v2/clients")
    st, txt = pr.call("GET", "/api/v2/presets")
    presets = as_json(txt).get("presets") or [None]
    first = presets[0] if isinstance(presets[0], dict) else {}
    payload = first.get("payload") or first.get("input") or first.get("data")
    if payload:
        payload = json.loads(json.dumps(payload))
        payload.update({"pan": PAN, "bank_account": BANK, "ifsc": IFSC})
        pr.call("POST", "/api/v2/compute", payload)
        pr.call("POST", "/api/v2/returns", {"client_id": client_id, "label": "FY2025-26", "input": payload})
        pr.call("GET", "/api/v2/returns")
    pr.call("GET", "/api/v2/me/export")
    pr.call("GET", "/api/v2/audit/verify")
    for path in extra_gets:
        pr.call("GET", path)
    return True


def analyse(pr):
    for label, status, body, headers, set_cookies in pr.log:
        is_reveal = "reveal" in label  # P4 route: a clear value is allowed there, and only there
        head_text = "\n".join("%s: %s" % kv for kv in headers.items())
        for place, text in (("body", body), ("header", head_text)):
            if is_reveal:
                continue
            for name, value in (("PAN", PAN), ("e-mail", EMAIL), ("bank account", BANK), ("IFSC", IFSC)):
                if value in text:
                    pr.find("P1", label, "planted %s in clear in the %s" % (name, place))
        if not is_reveal:
            for m in MASKED_PAN_RX.findall(body):
                if "*" in m and len(re.sub(r"[*]", "", m)) > 4:
                    pr.find("P3", label, "PAN mask shows %d of 10 characters (rule: last 4 only)" % len(re.sub(r"[*]", "", m)))
            if FULL_PAN_RX.search(body) and PAN not in body:
                pr.find("P1", label, "a PAN-shaped value in clear")
            for key, digits in KEYED_DIGITS_RX.findall(body):
                if SENSITIVE_KEY_RX.search(key) and digits != BANK:
                    pr.find("P1", label, "field %s holds a run of %d digits (account, phone or Aadhaar shaped)" % (key, len(digits)))
        if TOKEN_KEY_RX.search(body):
            pr.find("P6", label, "token or secret field in the JSON body (browsers must get the session in a cookie only)")
        if INTERNAL_KEY_RX.search(body):
            pr.find("P1", label, "internal field in the response (tenant_id, hash, salt or key): not on the allow-list")
        for raw in set_cookies:
            low = raw.lower()
            name = raw.split("=", 1)[0].strip()
            missing = []
            if "httponly" not in low:
                missing.append("HttpOnly")
            if "samesite=strict" not in low:
                missing.append("SameSite=Strict")
            if "secure" not in low.replace("samesite", ""):
                missing.append("Secure")
            if not name.startswith("__Host-"):
                missing.append("__Host- prefix")
            if missing:
                pr.find("P6", label, "cookie %s lacks: %s" % (name, ", ".join(missing)))


def main(argv):
    ap = argparse.ArgumentParser(description="Search the responses of a running server for sensitive data (synthetic data only)")
    ap.add_argument("base", nargs="?", default="http://127.0.0.1:8795")
    ap.add_argument("--extra-get", action="append", default=[], help="additional read-only route to probe")
    args = ap.parse_args(argv)
    pr = Probe(args.base)
    try:
        ok = exercise(pr, args.extra_get)
    except (urllib.error.URLError, OSError) as exc:
        print("egress_probe: cannot use the server at %s (%s)" % (args.base, exc))
        return 2
    if not ok:
        print("egress_probe: the server failed at registration; nothing was probed")
        return 2
    analyse(pr)
    seen = set()
    for rule, label, what in pr.findings:
        key = (rule, label, what)
        if key not in seen:
            seen.add(key)
            print("FINDING %s  %s  %s" % (rule, label, what))
    if seen:
        print("egress_probe: %d finding(s) over %d responses" % (len(seen), len(pr.log)))
        return 1
    print("egress_probe: CLEAN (0 findings) over %d responses" % len(pr.log))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
