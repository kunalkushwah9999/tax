#!/usr/bin/env python3
"""Compiled request-limit defects must fail behaviour assertions, not compilation. Never a security certification.

Each variant is one source file (RequestLimiter.java, Availability.java or Server.java) with one deliberate defect, compiled alone in a
throw-away folder against the current classes and run against RequestLimitTests with the mutated class first on the class path. The real
sources are never changed (their hashes are checked before and after). A variant that compiles and passes every test would mean the tests
cannot see that defect; the run stops with an error then.

Run after build.py: it uses build/classes, build/test-classes and build/dependency-classes. For a quick try on other class folders or a
single variant:
    check_request_limit_mutations.py --classes DIR --test-classes DIR --only NAME
Variants can be run in parts (e.g. --part 1/3); each part writes build/request_limit_mutation_part_N.json, and --merge builds the final
build/request_limit_mutation_results.json from all parts.
"""
from pathlib import Path
import argparse, hashlib, json, os, subprocess, sys, tempfile

ROOT = Path(__file__).resolve().parent
PKG = 'src/main/java/com/taxplatform/startup/'
FILES = {'limiter': PKG + 'RequestLimiter.java', 'availability': PKG + 'Availability.java', 'server': PKG + 'Server.java'}
REPLY = 'throw new Workspace.Problem(429, "REQUEST_LIMIT");'
TICK = '        try {\n            report();\n        } catch (RuntimeException ignored) {\n            // Reporting must never end the schedule or disturb the server.\n        }'
CLOSE_FLUSH = '        try {\n            report();\n        } catch (RuntimeException ignored) {\n            // The process is stopping.\n        }'
EMIT = '        try {\n            sink.accept(line);\n        } catch (RuntimeException ignored) {\n            // A broken log must not take the server down.\n        }'
LIMITER_CHECK = '        if (capacity < 1 || max < 1 || length.isZero() || length.isNegative()) {\n            throw new IllegalArgumentException("limiter settings must be positive");\n        }'
AVAIL_QUIET = '        if (events.isEmpty() && serverErrors == 0) {\n            return false;\n        }'
AVAIL_5XX = '                if (entry.getKey() >= 500) {\n                    serverErrors += delta;\n                }'
LIMITS_CHECK = ('if(anonymousSessions<1||signedInSessions<1||generalIdentities<1||signInAddresses<1||signInAccounts<1||receiptAddresses<1||reportEvery.isZero()||reportEvery.isNegative())'
                'throw new IllegalArgumentException("limits must be positive");')
GENERAL = 'generalLimits.admit(session==null?"anonymous:"+remote:Crypto.hash(session.token));'
# (name, file key, [(old, new), ...]) - every old text must occur exactly once in its file
variants = [
    # ---- the limiter table
    ('full_table_refuses_newcomers_as_5_4_0_did', 'limiter', [('            while (windows.size() >= capacity) {',
        '            if (windows.size() >= capacity) {\n                refused++;\n                ' + REPLY + '\n            }\n            while (windows.size() >= Integer.MAX_VALUE) {')]),
    ('newest_window_is_dropped_instead_of_the_oldest', 'limiter', [('oldest.next();',
        'String last = null; for (String key : windows.keySet()) { last = key; } oldest = windows.keySet().iterator(); while (oldest.hasNext()) { if (oldest.next().equals(last)) { break; } }')]),
    ('every_window_is_dropped_when_the_table_is_full', 'limiter', [('evicted++;', 'evicted++;\n                windows.clear();')]),
    ('table_holds_one_more_than_its_capacity', 'limiter', [('while (windows.size() >= capacity) {', 'while (windows.size() > capacity) {')]),
    ('ended_windows_are_never_dropped', 'limiter', [('        dropEnded(now);\n', '')]),
    ('live_windows_are_dropped_instead_of_ended_ones', 'limiter', [('!now.isBefore(oldest.next().until)', 'now.isBefore(oldest.next().until)')]),
    ('a_window_ends_one_instant_late', 'limiter', [('!now.isBefore(oldest.next().until)', 'now.isAfter(oldest.next().until)')]),
    ('allowance_one_attempt_too_many', 'limiter', [('if (window.attempts >= max) {', 'if (window.attempts > max) {')]),
    ('allowance_one_attempt_too_few', 'limiter', [('if (window.attempts >= max) {', 'if (window.attempts >= max - 1) {')]),
    ('a_refused_attempt_extends_the_window', 'limiter', [('final Instant until;', 'Instant until;'), ('refused++;', 'refused++;\n            window.until = now.plus(length);')]),
    ('window_length_ignored', 'limiter', [('window = new Window(now.plus(length));', 'window = new Window(now.plus(Duration.ofDays(1)));')]),
    ('refusals_not_counted', 'limiter', [('refused++;', '')]),
    ('early_drops_not_counted', 'limiter', [('evicted++;', '')]),
    ('ended_windows_counted_as_early_drops', 'limiter', [('!now.isBefore(oldest.next().until)) {\n            oldest.remove();', '!now.isBefore(oldest.next().until)) {\n            oldest.remove();\n            evicted++;')]),
    ('refusal_has_another_status', 'limiter', [(REPLY, 'throw new Workspace.Problem(503, "REQUEST_LIMIT");')]),
    ('refusal_has_another_code', 'limiter', [(REPLY, 'throw new Workspace.Problem(429, "TOO_MANY");')]),
    ('limiter_settings_not_validated', 'limiter', [(LIMITER_CHECK, '')]),
    ('limiter_ignores_its_clock', 'limiter', [('Instant now = clock.instant();', 'Instant now = Instant.now();')]),
    ('limiter_not_synchronized', 'limiter', [('synchronized void admit(String identity) {', 'void admit(String identity) {')]),
    # ---- the availability line
    ('a_quiet_interval_still_writes_a_line', 'availability', [(AVAIL_QUIET, '')]),
    ('server_errors_are_not_noteworthy', 'availability', [(AVAIL_5XX, '')]),
    ('client_errors_are_noteworthy', 'availability', [('if (entry.getKey() >= 500) {', 'if (entry.getKey() >= 400) {')]),
    ('counters_kept_elsewhere_are_ignored', 'availability', [('new LinkedHashMap<>(totals.get());', 'new LinkedHashMap<>();')]),
    ('counters_repeat_instead_of_showing_the_change', 'availability', [('        lastTotals = current;\n', '')]),
    ('answers_repeat_instead_of_showing_the_change', 'availability', [('lastResponses = statuses;', '')]),
    ('shed_connections_not_in_the_line', 'availability', [('current.put(SHED, shed.sum());', 'current.put(SHED, 0L);')]),
    ('dropped_sessions_not_in_the_line', 'availability', [('current.put(DROPPED, dropped.sum());', 'current.put(DROPPED, 0L);')]),
    ('capacity_refusals_not_in_the_line', 'availability', [('current.put(CAPACITY, capacity.sum());', 'current.put(CAPACITY, 0L);')]),
    ('gauges_missing_from_the_line', 'availability', [('line.put("gauges", new LinkedHashMap<String, Object>(gauges.get()));', 'line.put("gauges", new LinkedHashMap<String, Object>());')]),
    ('limits_line_without_the_limits', 'availability', [('line.put("limits", limits.get());', 'line.put("limits", new LinkedHashMap<String, Object>());')]),
    ('timer_never_writes', 'availability', [('timer.scheduleWithFixedDelay(this::tick, millis, millis, TimeUnit.MILLISECONDS);', 'timer.schedule(() -> { }, millis, TimeUnit.MILLISECONDS);')]),
    ('close_does_not_write_the_last_interval', 'availability', [(CLOSE_FLUSH, '')]),
    ('close_does_not_stop_the_timer', 'availability', [('            stopped.shutdownNow();\n', '')]),
    ('a_failing_sink_breaks_reporting', 'availability', [(EMIT, '        sink.accept(line);')]),
    ('a_failing_counter_ends_the_schedule', 'availability', [(TICK, '        report();')]),
    # ---- the server's wiring
    ('receipt_checks_use_the_sign_in_address_table', 'server', [('receiptLimits.admit(remote);', 'signInAddressLimits.admit(remote);')]),
    ('user_names_use_the_address_table', 'server', [('signInAccountLimits.admit(Crypto.hash(login));', 'signInAddressLimits.admit(Crypto.hash(login));')]),
    ('addresses_use_the_user_name_table', 'server', [('signInAddressLimits.admit(remote);', 'signInAccountLimits.admit(remote);')]),
    ('page_requests_not_limited', 'server', [(GENERAL, '')]),
    ('sign_in_addresses_not_limited', 'server', [('signInAddressLimits.admit(remote);', '')]),
    ('sign_in_user_names_not_limited', 'server', [('signInAccountLimits.admit(Crypto.hash(login));', '')]),
    ('receipt_checks_not_limited', 'server', [('receiptLimits.admit(remote);', '')]),
    ('page_request_identity_is_the_address_only', 'server', [(GENERAL, 'generalLimits.admit("anonymous:"+remote);')]),
    ('page_request_allowance_changed', 'server', [('GENERAL_REQUESTS=180,', 'GENERAL_REQUESTS=18000,')]),
    ('user_name_allowance_changed', 'server', [('SIGN_IN_ACCOUNT_ATTEMPTS=10,', 'SIGN_IN_ACCOUNT_ATTEMPTS=100,')]),
    ('sign_in_address_allowance_changed', 'server', [('SIGN_IN_ADDRESS_ATTEMPTS=30,', 'SIGN_IN_ADDRESS_ATTEMPTS=300,')]),
    ('receipt_allowance_changed', 'server', [('RECEIPT_ATTEMPTS=30,', 'RECEIPT_ATTEMPTS=300,')]),
    ('page_request_window_changed', 'server', [('GENERAL_WINDOW=Duration.ofMinutes(1)', 'GENERAL_WINDOW=Duration.ofMinutes(10)')]),
    ('sign_in_window_changed', 'server', [('SIGN_IN_WINDOW=Duration.ofMinutes(15)', 'SIGN_IN_WINDOW=Duration.ofMinutes(5)')]),
    ('injected_page_request_table_size_ignored', 'server', [('limits.generalIdentities(),GENERAL_REQUESTS', 'GENERAL_IDENTITY_LIMIT,GENERAL_REQUESTS')]),
    ('injected_sign_in_table_sizes_ignored', 'server', [('limits.signInAddresses(),SIGN_IN_ADDRESS_ATTEMPTS', 'SIGN_IN_ADDRESS_LIMIT,SIGN_IN_ADDRESS_ATTEMPTS'),
                                                          ('limits.signInAccounts(),SIGN_IN_ACCOUNT_ATTEMPTS', 'SIGN_IN_ACCOUNT_LIMIT,SIGN_IN_ACCOUNT_ATTEMPTS')]),
    ('injected_receipt_table_size_ignored', 'server', [('limits.receiptAddresses(),RECEIPT_ATTEMPTS', 'RECEIPT_ADDRESS_LIMIT,RECEIPT_ATTEMPTS')]),
    ('shipped_page_request_table_size_changed', 'server', [('GENERAL_IDENTITY_LIMIT=8192,', 'GENERAL_IDENTITY_LIMIT=2048,')]),
    ('shipped_sign_in_address_table_size_changed', 'server', [('SIGN_IN_ADDRESS_LIMIT=16384,', 'SIGN_IN_ADDRESS_LIMIT=2048,')]),
    ('shipped_user_name_table_size_changed', 'server', [('SIGN_IN_ACCOUNT_LIMIT=16384,', 'SIGN_IN_ACCOUNT_LIMIT=2048,')]),
    ('shipped_receipt_table_size_changed', 'server', [('RECEIPT_ADDRESS_LIMIT=4096,', 'RECEIPT_ADDRESS_LIMIT=1024,')]),
    ('limits_below_one_accepted', 'server', [(LIMITS_CHECK, '')]),
    ('shed_connections_not_counted', 'server', [('availability.shed();super.rejectedExecution(task,executor);', 'super.rejectedExecution(task,executor);')]),
    ('shed_connections_no_longer_refused', 'server', [('availability.shed();super.rejectedExecution(task,executor);', 'availability.shed();')]),
    ('capacity_refusals_not_counted', 'server', [('if(problem.code.equals("SESSION_CAPACITY"))availability.capacityRefused();', '')]),
    ('dropped_sessions_not_counted', 'server', [('availability.anonymousSessionDropped();', '')]),
    ('answers_not_counted', 'server', [('availability.response(exchange.getResponseCode());', '')]),
    ('availability_never_started', 'server', [('http.start();availability.start(limits.reportEvery());', 'http.start();')]),
    ('availability_not_flushed_on_close', 'server', [('pool.shutdownNow();availability.close();', 'pool.shutdownNow();')]),
    ('limits_line_shows_the_wrong_allowance', 'server', [('row.put("attempts",table.max());', 'row.put("attempts",table.capacity());')]),
    ('session_gauges_swapped', 'server', [('gauges.put("anonymous_sessions",(long)sessionsHeld(false));gauges.put("signed_in_sessions",(long)sessionsHeld(true));',
                                           'gauges.put("anonymous_sessions",(long)sessionsHeld(true));gauges.put("signed_in_sessions",(long)sessionsHeld(false));')]),
    ('refusal_counter_reads_the_drop_counter', 'server', [('totals.put("request_limit_"+table.name(),table.refused());', 'totals.put("request_limit_"+table.name(),table.evicted());')]),
]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
arguments = argparse.ArgumentParser()
arguments.add_argument('--classes', type=Path, default=ROOT / 'build/classes')
arguments.add_argument('--test-classes', type=Path, default=ROOT / 'build/test-classes')
arguments.add_argument('--only', default=None)
arguments.add_argument('--part', default=None, help='i/n: run every n-th variant starting at the i-th (1-based)')
arguments.add_argument('--start-at', default=None, help='skip the variants that come before this one (a quick way to continue an interrupted trial)')
arguments.add_argument('--merge', action='store_true')
arguments.add_argument('--skip-clean-run', action='store_true')
options = arguments.parse_args()
DEPENDENCIES = ROOT / 'build/dependency-classes'  # classes of the three component jars: enough to compile against
COMPONENT_JARS = [ROOT.parent / 'java_result_safety/build/tax-result-safety-0.1.4.jar', ROOT.parent / 'tax_engine/build/tax-planner-workbench-0.1.0.jar',
                  ROOT.parent / 'local_app/build/tax-preparation-local-demo-0.4.0.jar']  # the jars themselves are needed to run (they hold resources too)
names = [v[0] for v in variants]
assert len(names) == len(set(names)), 'variant names must be unique'
before = {str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / 'src').rglob('*.java'))}
sources = {key: (ROOT / path).read_text(encoding='utf-8') for key, path in FILES.items()}
results = []


def build_and_run(key, mutated_text):
    """Compile only the (possibly mutated) source file against the current classes, then run the tests with it first on the class path."""
    with tempfile.TemporaryDirectory(prefix='request-limit-defect-') as temp:
        folder = Path(temp)
        (folder / 'main').mkdir()
        source = folder / Path(FILES[key]).name
        source.write_text(mutated_text, encoding='utf-8')
        flags = ['--release', '17', '--add-modules', 'jdk.httpserver', '-encoding', 'UTF-8', '-proc:none', '-Xlint:all', '-Werror']
        compiled = subprocess.run(['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main', *flags, '-cp', os.pathsep.join([str(options.classes), str(DEPENDENCIES)]),
                                   '-d', str(folder / 'main'), str(source)], capture_output=True, text=True, timeout=120)
        if compiled.returncode:
            return compiled, None
        classpath = os.pathsep.join([str(folder / 'main'), str(options.test_classes), str(options.classes), str(ROOT / 'src/main/resources'), *[str(j) for j in COMPONENT_JARS]])
        return compiled, subprocess.run(['java', '--add-modules', 'jdk.httpserver', '-cp', classpath, 'com.taxplatform.startup.RequestLimitTests'],
                                        capture_output=True, text=True, timeout=300)


if options.merge:
    merged = []
    parts = sorted((ROOT / 'build').glob('request_limit_mutation_part_*.json'))
    assert parts, 'no part files to merge'
    for part in parts:
        merged.extend(json.loads(part.read_text(encoding='utf-8'))['variants'])
    got = sorted(v['name'] for v in merged)
    assert got == sorted(names), ('parts do not cover every variant exactly once', sorted(set(names) - set(got)), [n for n in got if got.count(n) > 1])
    report = {'request_limit_compiled_defects': len(merged), 'request_limit_detected_defects': len(merged), 'source_preserved': True,
              'inputs': before, 'variants': sorted(merged, key=lambda v: names.index(v['name'])), 'conformance_certification': False, 'security_audit': False, 'tax_approval': False}
    (ROOT / 'build' / 'request_limit_mutation_results.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k not in ('inputs', 'variants')}, indent=2))
    sys.exit(0)

if not options.skip_clean_run:
    compiled, clean = build_and_run('limiter', sources['limiter'])
    if clean is None or clean.returncode:
        raise SystemExit('The unmutated sources must pass their own request-limit tests first.\n' + compiled.stdout + compiled.stderr + (clean.stdout + clean.stderr if clean else ''))
selected = [v for v in variants if options.only in (None, v[0])]
if options.start_at:
    selected = selected[[v[0] for v in selected].index(options.start_at):]
if options.part:
    index, total = (int(x) for x in options.part.split('/'))
    selected = selected[index - 1::total]
assert selected, 'no variant selected'
for name, key, pairs in selected:
    text = sources[key]
    for old, new in pairs:
        assert text.count(old) == 1, (name, old[:70], text.count(old))
        text = text.replace(old, new)
    compiled, run = build_and_run(key, text)
    if run is None:
        raise RuntimeError('Compile failure is not behavioural evidence: ' + name + '\n' + compiled.stdout + compiled.stderr)
    if run.returncode == 0 or 'AssertionError' not in run.stderr:
        raise RuntimeError('Expected behavioural failure missing: ' + name + '\n' + run.stdout + run.stderr)
    failed_at = next((line for line in run.stderr.splitlines() if 'AssertionError' in line), '')
    results.append({'name': name, 'file': Path(FILES[key]).name, 'compiled': True, 'behavioral_assertion_failed': True, 'first_failure': failed_at.split('AssertionError: ', 1)[-1][:170]})
    print('Detected ' + name + '  <-  ' + results[-1]['first_failure'], flush=True)
assert before == {str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / 'src').rglob('*.java'))}
if options.only is not None:
    sys.exit(0)
if options.part:
    (ROOT / 'build' / ('request_limit_mutation_part_%d.json' % index)).write_text(json.dumps({'variants': results}, indent=2) + '\n', encoding='utf-8')
    print('part %s: %d variants detected' % (options.part, len(results)))
    sys.exit(0)
report = {'request_limit_compiled_defects': len(results), 'request_limit_detected_defects': len(results), 'source_preserved': True,
          'inputs': before, 'variants': results, 'conformance_certification': False, 'security_audit': False, 'tax_approval': False}
(ROOT / 'build' / 'request_limit_mutation_results.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: v for k, v in report.items() if k not in ('inputs', 'variants')}, indent=2))
