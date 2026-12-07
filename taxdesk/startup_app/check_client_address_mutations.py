#!/usr/bin/env python3
"""Compiled client-address defects must fail behaviour assertions, not compilation. Never a security certification."""
from pathlib import Path
import hashlib, json, os, shutil, subprocess, tempfile
ROOT = Path(__file__).resolve().parent
TARGET = 'src/main/java/com/taxplatform/startup/ClientAddress.java'
TESTS = 'src/test/java/com/taxplatform/startup/ClientAddressTests.java'
TRUST = 'if (trustProxy && realIp != null && realIp.size() == 1) {'
FORMAT = 'return String.format(Locale.ROOT, "%x:%x:%x:%x::/64", words[0], words[1], words[2], words[3]);'
variants = [
    ('header_trusted_without_a_proxy', TRUST, 'if (realIp != null && realIp.size() == 1) {'),
    ('header_ignored_behind_the_proxy', TRUST, 'if (false) {'),
    ('repeated_headers_accepted', TRUST, 'if (trustProxy && realIp != null && realIp.size() >= 1) {'),
    ('fallback_is_not_the_peer_address', 'return peer.getHostAddress();', 'return "shared";'),
    ('surrounding_spaces_not_stripped', 'String value = text.strip();', 'String value = text;'),
    ('ipv6_identity_not_grouped', FORMAT, 'return String.format(Locale.ROOT, "%x:%x:%x:%x:%x:%x:%x:%x", words[0], words[1], words[2], words[3], words[4], words[5], words[6], words[7]);'),
    ('ipv6_grouped_too_coarsely', FORMAT, 'return String.format(Locale.ROOT, "%x:%x:%x:0::/64", words[0], words[1], words[2]);'),
    ('mapped_ipv4_not_folded', 'words[4] == 0 && words[5] == 0xffff;', 'words[4] == 0 && words[5] == 0xffff && false;'),
    ('ipv4_compatible_treated_as_mapped', 'words[4] == 0 && words[5] == 0xffff;', 'words[4] == 0 && (words[5] == 0xffff || words[5] == 0);'),
    ('mapped_check_ignores_an_earlier_word', 'words[2] == 0 && words[3] == 0 && words[4] == 0', 'words[2] == 0 && words[4] == 0'),
    ('leading_zero_octets_accepted', "if (part.isEmpty() || part.length() > 3 || (part.length() > 1 && part.charAt(0) == '0')) {", 'if (part.isEmpty() || part.length() > 3) {'),
    ('octets_above_255_accepted', 'if (value > 255) {', 'if (value > 999) {'),
    ('non_hex_characters_accepted', 'if (digit < 0) {', 'if (digit < -1000) {'),
    ('empty_ipv6_groups_accepted', 'if (token.isEmpty() || token.length() > 4) {', 'if (token.length() > 4) {'),
    ('five_digit_ipv6_groups_accepted', 'if (token.isEmpty() || token.length() > 4) {', 'if (token.isEmpty() || token.length() > 5) {'),
    ('embedded_ipv4_allowed_anywhere', 'int[] four = i == tokens.length - 1 && mayEndWithIpv4 ? ipv4(token) : null;', 'int[] four = ipv4(token);'),
    ('wrong_number_of_groups_accepted', 'if (gap < 0 ? total != 8 : total > 7) {', 'if (false) {'),
]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before = {str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / 'src').rglob('*.java'))}
results = []


def build_and_run(main_text):
    with tempfile.TemporaryDirectory(prefix='client-address-defect-') as temp:
        folder = Path(temp)
        (folder / 'main').mkdir()
        (folder / 'test').mkdir()
        (folder / 'ClientAddress.java').write_text(main_text, encoding='utf-8')
        flags = ['--release', '17', '-encoding', 'UTF-8', '-proc:none', '-Xlint:all', '-Werror']
        compiled = subprocess.run(['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main', *flags, '-d', str(folder / 'main'), str(folder / 'ClientAddress.java'), str(ROOT / TESTS)],
                                  capture_output=True, text=True, timeout=60)
        if compiled.returncode:
            return compiled, None
        return compiled, subprocess.run(['java', '-cp', str(folder / 'main'), 'com.taxplatform.startup.ClientAddressTests'], capture_output=True, text=True, timeout=60)


original = (ROOT / TARGET).read_text(encoding='utf-8')
compiled, clean = build_and_run(original)
if clean is None or clean.returncode:
    raise SystemExit('The unmutated client-address code must pass its own tests first.\n' + compiled.stdout + compiled.stderr + (clean.stderr if clean else ''))
for name, old, new in variants:
    assert original.count(old) == 1, (name, original.count(old))
    compiled, run = build_and_run(original.replace(old, new))
    if run is None:
        raise RuntimeError('Compile failure is not behavioural evidence: ' + name + '\n' + compiled.stdout + compiled.stderr)
    if run.returncode == 0 or 'AssertionError' not in run.stderr:
        raise RuntimeError('Expected behavioural failure missing: ' + name + '\n' + run.stdout + run.stderr)
    results.append({'name': name, 'compiled': True, 'behavioral_assertion_failed': True})
    print('Detected ' + name, flush=True)
assert before == {str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / 'src').rglob('*.java'))}
report = {'client_address_compiled_defects': len(results), 'client_address_detected_defects': len(results), 'source_preserved': True,
          'inputs': before, 'variants': results, 'conformance_certification': False, 'security_audit': False, 'tax_approval': False}
(ROOT / 'build' / 'client_address_mutation_results.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: v for k, v in report.items() if k != 'inputs'}, indent=2))
