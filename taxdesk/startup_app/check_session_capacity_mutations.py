#!/usr/bin/env python3
"""Compiled session-capacity defects must fail behaviour assertions, not compilation. Never a security certification.

Each variant is Server.java with one deliberate defect in the session limits, compiled in a throw-away folder and run against
SessionCapacityTests. The real sources are never changed (their hashes are checked before and after).

Run after build.py: it uses build/classes, build/test-classes and build/dependency-classes. For a quick try on other class folders:
    check_session_capacity_mutations.py --classes DIR --test-classes DIR --only NAME
"""
from pathlib import Path
import argparse, hashlib, json, os, subprocess, sys, tempfile

ROOT = Path(__file__).resolve().parent
TARGET = 'src/main/java/com/taxplatform/startup/Server.java'
EARLY = 'if(session.userId==null&&sessionsHeld(true)>=signedInSessionLimit)throw new Workspace.Problem(503,"SESSION_CAPACITY");'
ISSUE = 'if(!anonymous){if(sessionsHeld(true)>=signedInSessionLimit)throw new Workspace.Problem(503,"SESSION_CAPACITY");return;}'
LOOP = 'while(held>=anonymousSessionLimit){'
variants = [
    # the 5.3.1 behaviour: one shared limit, so page views fill the places that sign-ins need
    ('one_shared_limit_for_page_views_and_signed_in_sessions', 'private void makeRoom(boolean anonymous){',
     'private void makeRoom(boolean anonymous){if(sessions.size()>=signedInSessionLimit)throw new Workspace.Problem(503,"SESSION_CAPACITY");'),
    ('full_anonymous_table_refuses_new_visitors', LOOP,
     'if(held>=anonymousSessionLimit)throw new Workspace.Problem(503,"SESSION_CAPACITY");while(held>=Integer.MAX_VALUE){'),
    # which anonymous session goes, and how many
    ('newest_anonymous_session_dropped_first', '.expires.isBefore(oldestExpiry)', '.expires.isAfter(oldestExpiry)'),
    ('page_views_can_drop_signed_in_sessions', 'if(e.getValue().userId!=null)continue;if(oldestExpiry==null', 'if(oldestExpiry==null'),
    ('anonymous_limit_one_too_many', LOOP, 'while(held>anonymousSessionLimit){'),
    ('every_anonymous_session_dropped_when_full', LOOP, 'int target=held>=anonymousSessionLimit?0:held;while(held>target){'),
    ('eviction_forgets_to_remove', 'sessions.remove(oldest);availability.anonymousSessionDropped();held--;', 'availability.anonymousSessionDropped();held--;'),
    # the signed-in side
    ('signed_in_limit_not_enforced_when_the_session_is_issued', ISSUE, 'if(!anonymous){return;}'),
    ('signed_in_limit_one_too_many_when_the_session_is_issued', 'if(!anonymous){if(sessionsHeld(true)>=signedInSessionLimit)', 'if(!anonymous){if(sessionsHeld(true)>signedInSessionLimit)'),
    ('no_early_refusal_before_the_password_is_hashed', EARLY, ''),
    ('early_refusal_also_blocks_a_signed_in_person_signing_in_again', 'if(session.userId==null&&sessionsHeld(true)>=signedInSessionLimit)', 'if(sessionsHeld(true)>=signedInSessionLimit)'),
    ('early_refusal_counts_page_views_as_signed_in', 'if(session.userId==null&&sessionsHeld(true)>=signedInSessionLimit)',
     'if(session.userId==null&&sessionsHeld(false)+sessionsHeld(true)>=signedInSessionLimit)'),
    ('early_refusal_has_another_code', EARLY, EARLY.replace('SESSION_CAPACITY', 'SESSION_FULL')),
    # counting
    ('every_session_counted_as_signed_in_and_as_anonymous', 'if((s.userId!=null)==signedIn)held++;', 'held++;'),
    ('signed_in_and_anonymous_counts_swapped', '(s.userId!=null)==signedIn', '(s.userId==null)==signedIn'),
    # the limits themselves
    ('anonymous_limit_constant_changed', 'ANONYMOUS_SESSION_LIMIT=500;', 'ANONYMOUS_SESSION_LIMIT=5000;'),
    ('signed_in_limit_constant_changed', 'SIGNED_IN_SESSION_LIMIT=1000;', 'SIGNED_IN_SESSION_LIMIT=10000;'),
    ('limits_below_one_accepted', 'if(anonymousSessions<1||signedInSessions<1||', 'if('),
    ('injected_limits_ignored', 'this.anonymousSessionLimit=limits.anonymousSessions();this.signedInSessionLimit=limits.signedInSessions();',
     'this.anonymousSessionLimit=ANONYMOUS_SESSION_LIMIT;this.signedInSessionLimit=SIGNED_IN_SESSION_LIMIT;'),
]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
arguments = argparse.ArgumentParser()
arguments.add_argument('--classes', type=Path, default=ROOT / 'build/classes')
arguments.add_argument('--test-classes', type=Path, default=ROOT / 'build/test-classes')
arguments.add_argument('--only', default=None)
options = arguments.parse_args()
DEPENDENCIES = ROOT / 'build/dependency-classes'  # classes of the three component jars: enough to compile against
COMPONENT_JARS = [ROOT.parent / 'java_result_safety/build/tax-result-safety-0.1.4.jar', ROOT.parent / 'tax_engine/build/tax-planner-workbench-0.1.0.jar',
                  ROOT.parent / 'local_app/build/tax-preparation-local-demo-0.4.0.jar']  # the jars themselves are needed to run (they hold resources too)
before = {str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / 'src').rglob('*.java'))}
results = []


def build_and_run(server_text):
    """Compile only the (possibly mutated) Server.java against the current classes, then run the session tests with it first on the class path."""
    with tempfile.TemporaryDirectory(prefix='session-capacity-defect-') as temp:
        folder = Path(temp)
        (folder / 'main').mkdir()
        (folder / 'Server.java').write_text(server_text, encoding='utf-8')
        flags = ['--release', '17', '--add-modules', 'jdk.httpserver', '-encoding', 'UTF-8', '-proc:none', '-Xlint:all', '-Werror']
        compiled = subprocess.run(['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main', *flags, '-cp', os.pathsep.join([str(options.classes), str(DEPENDENCIES)]),
                                   '-d', str(folder / 'main'), str(folder / 'Server.java')], capture_output=True, text=True, timeout=120)
        if compiled.returncode:
            return compiled, None
        classpath = os.pathsep.join([str(folder / 'main'), str(options.test_classes), str(options.classes), str(ROOT / 'src/main/resources'), *[str(j) for j in COMPONENT_JARS]])
        return compiled, subprocess.run(['java', '--add-modules', 'jdk.httpserver', '-cp', classpath, 'com.taxplatform.startup.SessionCapacityTests'],
                                        capture_output=True, text=True, timeout=240)


original = (ROOT / TARGET).read_text(encoding='utf-8')
compiled, clean = build_and_run(original)
if clean is None or clean.returncode:
    raise SystemExit('The unmutated server must pass its own session-capacity tests first.\n' + compiled.stdout + compiled.stderr + (clean.stdout + clean.stderr if clean else ''))
selected = [v for v in variants if options.only in (None, v[0])]
for name, old, new in selected:
    assert original.count(old) == 1, (name, original.count(old))
    compiled, run = build_and_run(original.replace(old, new))
    if run is None:
        raise RuntimeError('Compile failure is not behavioural evidence: ' + name + '\n' + compiled.stdout + compiled.stderr)
    if run.returncode == 0 or 'AssertionError' not in run.stderr:
        raise RuntimeError('Expected behavioural failure missing: ' + name + '\n' + run.stdout + run.stderr)
    failed_at = next((line for line in run.stderr.splitlines() if 'AssertionError' in line), '')
    results.append({'name': name, 'compiled': True, 'behavioral_assertion_failed': True, 'first_failure': failed_at.split('AssertionError: ', 1)[-1][:160]})
    print('Detected ' + name + '  <-  ' + results[-1]['first_failure'], flush=True)
assert before == {str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / 'src').rglob('*.java'))}
if options.only is not None:
    sys.exit(0)
report = {'session_capacity_compiled_defects': len(results), 'session_capacity_detected_defects': len(results), 'source_preserved': True,
          'inputs': before, 'variants': results, 'conformance_certification': False, 'security_audit': False, 'tax_approval': False}
(ROOT / 'build' / 'session_capacity_mutation_results.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: v for k, v in report.items() if k not in ('inputs', 'variants')}, indent=2))
