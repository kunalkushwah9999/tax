#!/usr/bin/env python3
"""Real HTTP checks of the request counters with the shipped table sizes, on a real server process. Linux loopback 127.x.y.z stands in
for different visitors: every request below comes from its own source address, which is what a crowd (or a person with many
addresses) looks like to the server.

What this proves, on the real server and the shipped sizes: more addresses than the page-request table holds (9,000 against 8,192),
more addresses and user names than the sign-in tables hold (17,000 against 16,384) and more addresses than the receipt table holds
(4,200 against 4,096) are all answered, nobody gets 429 for lack of room, and a registered person can still sign in from a new address
right after each flood. 5.4.0 refused every newcomer once 2,048 identities were remembered, and its receipt checks used the sign-in
table, so 2,100 receipt checks from 2,100 addresses locked every new sign-in out for 15 minutes. It also proves that the per-identity
allowances still hold (180 page requests a minute per address, 10 sign-in attempts per user name) and that the server's log carries
the limits line and availability lines with the table pressure and no address, user name or token, and that whatever has not been
reported yet is written when the server process is stopped.
What it does not prove: production capacity, behaviour behind a real reverse proxy, a flood that is faster than the four request
threads can answer (the load probe measures overload), or anything about tax output.

Synthetic data only."""
from pathlib import Path
import base64, concurrent.futures, hashlib, http.client, json, os, queue, socket, subprocess, sys, tempfile, threading, time, unittest, uuid

ROOT = Path(__file__).resolve().parent
VERSION = '5.5.0'
PASSWORD = 'Sample-' + uuid.uuid4().hex
SHIPPED = {'general': 8192, 'sign_in_address': 16384, 'sign_in_account': 16384, 'receipts': 4096}
PAGE_ADDRESSES = 9000       # more than the 8,192 page-request identities, and more than 4 times the 2,048 of 5.4.0
SIGN_IN_ADDRESSES = 17000   # more than the 16,384 sign-in address and user-name identities
RECEIPT_ADDRESSES = 4200    # more than the 4,096 receipt identities; 5.4.0 locked sign-ins out after 2,048
WORKERS = 6
SERVER = None


def free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


def peer(block, number):
    """The number-th address of a block: 127.<block>.<number // 250>.<1 + number % 250>, up to 63,000 addresses per block."""
    return '127.%d.%d.%d' % (block, number // 250, 1 + number % 250)


def run_parallel(function, items):
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        return list(pool.map(function, items))


class Server:
    """One real server process (direct on loopback, shipped defaults), its whole output, and a raw HTTP client that picks its source address."""

    def __init__(self, directory):
        self.port = free_port()
        self.authority = '127.0.0.1:%d' % self.port
        self.origin = 'http://' + self.authority
        self.cookie = 'tax_startup_session'
        self.lines = []
        self.process = subprocess.Popen([sys.executable, str(ROOT / 'run.py'), '--port', str(self.port), '--data-dir', str(directory)],
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT)
        ready = queue.Queue()

        def read():
            for line in self.process.stdout:
                self.lines.append(line.rstrip('\n'))
                if line.startswith('STARTUP_URL='):
                    ready.put(line.strip())

        threading.Thread(target=read, daemon=True).start()
        ready.get(timeout=30)

    def stop(self):
        self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)

    def call(self, method, path, body=None, session=None, source='127.0.0.1', retries=3):
        """(status, parsed JSON or None, Set-Cookie). A reset connection (the server shed it under load) is retried: it is not an answer."""
        last = None
        for attempt in range(retries + 1):
            try:
                return self._call(method, path, body, session, source)
            except (OSError, http.client.HTTPException) as error:
                last = error
                time.sleep(0.05 * (attempt + 1))
        raise last

    def _call(self, method, path, body, session, source):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60, source_address=(source, 0))
        try:
            connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            connection.putheader('Host', self.authority)
            if session:
                connection.putheader('Cookie', self.cookie + '=' + session['token'])
            data = None
            if method == 'POST':
                data = json.dumps(body if body is not None else {}).encode()
                connection.putheader('Origin', self.origin)
                connection.putheader('Content-Type', 'application/json')
                connection.putheader('Content-Length', str(len(data)))
                if session:
                    connection.putheader('X-CSRF-Token', session['csrf'])
            connection.endheaders(data)
            response = connection.getresponse()
            raw = response.read()
            parsed = json.loads(raw) if 'json' in (response.getheader('Content-Type') or '') else None
            return response.status, parsed, response.getheader('Set-Cookie')
        finally:
            connection.close()

    def visit(self, source):
        """A page view: (status, session or None)."""
        status, data, cookie = self.call('GET', '/api/bootstrap', source=source)
        if status != 200:
            return status, None
        return status, {'token': cookie.split(';', 1)[0].split('=', 1)[1], 'csrf': data['csrf_token']}

    def register(self, name, source):
        status, session = self.visit(source)
        assert status == 200, status
        status, data, cookie = self.call('POST', '/api/register', {'username': name, 'display_name': 'Sample ' + name, 'password': PASSWORD}, session, source)
        assert status == 200, (status, data)
        return {'token': cookie.split(';', 1)[0].split('=', 1)[1], 'csrf': data['csrf_token']}

    def sign_in(self, name, password, source):
        """(status, body) of a sign-in from `source` with a page view of its own."""
        status, session = self.visit(source)
        if status != 200:
            return status, None
        status, data, _ = self.call('POST', '/api/login', {'username': name, 'password': password}, session, source)
        return status, data


class RequestLimitsHttp(unittest.TestCase):
    """The tests share one server and one run of floods, so they are numbered: they must run in this order."""

    @classmethod
    def setUpClass(cls):
        SERVER.register('steady_user', '127.30.0.1')

    def test_01_more_addresses_than_the_page_request_table_holds_are_all_answered(self):
        statuses = run_parallel(lambda i: SERVER.call('GET', '/api/health', source=peer(10, i))[0], range(PAGE_ADDRESSES))
        self.assertEqual(len(statuses), PAGE_ADDRESSES)
        self.assertEqual(sorted(set(statuses)), [200], 'every page request was answered; none got 429 for lack of room in the table')
        status, session = SERVER.visit(peer(10, PAGE_ADDRESSES + 5))
        self.assertEqual(status, 200, 'a new visitor right after the flood is served')
        self.assertEqual(SERVER.call('GET', '/api/health', None, session, peer(10, PAGE_ADDRESSES + 5))[0], 200, 'and so is that visitor\'s next request')

    def test_02_one_address_still_gets_180_page_requests_a_minute_and_no_more(self):
        source = peer(13, 1)
        results = [SERVER.call('GET', '/api/health', source=source)[:2] for _ in range(181)]
        self.assertEqual([status for status, _ in results[:180]], [200] * 180)
        self.assertEqual((results[180][0], results[180][1]['status']), (429, 'REQUEST_LIMIT'), 'the 181st request in the window')

    def test_03_more_addresses_and_user_names_than_the_sign_in_tables_hold_do_not_lock_anybody_out(self):
        def attempt(i):
            source = peer(11, i)
            status, session = SERVER.visit(source)
            if status != 200:
                return ('visit', status)
            status, _, _ = SERVER.call('POST', '/api/login', {'username': 'an_over_long_user_name_%016d' % i, 'password': 'x'}, session, source)
            return ('login', status)

        results = run_parallel(attempt, range(SIGN_IN_ADDRESSES))
        self.assertEqual(len(results), SIGN_IN_ADDRESSES)
        self.assertEqual(sorted(set(results)), [('login', 400)], 'every attempt was answered as an invalid name; none was refused for lack of room')
        status, data = SERVER.sign_in('steady_user', PASSWORD, peer(20, 1))
        self.assertEqual(status, 200, 'a registered person signs in from a new address right after the flood: %r' % (data,))

    def test_04_receipt_checks_from_many_addresses_do_not_use_up_sign_in_places(self):
        def check(i):
            source = peer(12, i)
            status, session = SERVER.visit(source)
            if status != 200:
                return ('visit', status)
            token = base64.urlsafe_b64encode(os.urandom(32)).rstrip(b'=').decode()
            status, data, _ = SERVER.call('POST', '/api/account-deletion/status', {'receipt_token': token}, session, source)
            return ('receipt', status, data['status'] if data else None)

        results = run_parallel(check, range(RECEIPT_ADDRESSES))
        self.assertEqual(sorted(set(results)), [('receipt', 404, 'ERASURE_RECEIPT_NOT_FOUND')], 'every receipt check was answered; none was refused')
        status, data = SERVER.sign_in('steady_user', PASSWORD, peer(20, 2))
        self.assertEqual(status, 200, 'sign-in from a new address after %d receipt checks (5.4.0 refused it after 2,048): %r' % (RECEIPT_ADDRESSES, data))

    def test_05_one_user_name_is_still_stopped_at_10_attempts(self):
        source = peer(14, 1)
        status, session = SERVER.visit(source)
        self.assertEqual(status, 200)
        results = []
        for _ in range(11):
            status, data, _ = SERVER.call('POST', '/api/login', {'username': 'ghost_user', 'password': 'not-the-password'}, session, source)
            results.append((status, data['status']))
        self.assertEqual(results[:10], [(401, 'LOGIN_FAILED')] * 10, 'ten attempts on one name are answered')
        self.assertEqual(results[10], (429, 'REQUEST_LIMIT'), 'the 11th is refused')
        status, data = SERVER.sign_in('steady_user', PASSWORD, peer(20, 3))
        self.assertEqual(status, 200, 'another person is not affected')

    def test_06_the_server_log_carries_the_limits_and_the_table_pressure_and_no_personal_data(self):
        limits = [json.loads(line) for line in SERVER.lines if line.startswith('{"event":"availability_limits"')]
        self.assertEqual(len(limits), 1, 'the limits line is written once, after the start-up banner')
        output = [line for line in SERVER.lines if not line.startswith('Picked up ')]  # the JVM's own notice about JAVA_TOOL_OPTIONS is not the server's output
        banner = [i for i, line in enumerate(output) if line.startswith('STARTUP_URL=')]
        self.assertEqual(banner, [0], 'the start-up banner is still the first line of the server output')
        shown = limits[0]['limits']
        self.assertEqual({name: shown[name]['identities'] for name in SHIPPED}, SHIPPED)
        self.assertEqual((shown['general']['attempts'], shown['general']['window_seconds']), (180, 60))
        self.assertEqual((shown['sign_in_account']['attempts'], shown['sign_in_account']['window_seconds']), (10, 900))
        self.assertEqual((shown['sign_in_address']['attempts'], shown['receipts']['attempts']), (30, 30))
        self.assertEqual((shown['anonymous_sessions'], shown['signed_in_sessions'], shown['workers'], shown['queued_requests']), (500, 1000, 4, 64))
        wanted = {'limit_entries_evicted_' + name for name in SHIPPED} | {'anonymous_sessions_dropped'}
        seen, deadline = {}, time.time() + 150  # the server writes a line once a minute; the floods above ended less than a minute ago
        while time.time() < deadline:
            lines = [json.loads(line) for line in list(SERVER.lines) if line.startswith('{"event":"availability"')]
            seen = {}
            for line in lines:
                for name, count in line['events'].items():
                    seen[name] = seen.get(name, 0) + count
            if wanted <= set(seen):
                break
            time.sleep(2)
        self.assertTrue(wanted <= set(seen), 'table pressure reported for every table: %r' % (seen,))
        self.assertEqual(seen.get('request_limit_general', 0), 1, 'exactly the one refused page request of test 02 (and no refusal for lack of room)')
        self.assertEqual(seen.get('request_limit_sign_in_account', 0), 1, 'exactly the one refused 11th attempt of test 05')
        self.assertEqual(seen.get('request_limit_sign_in_address', 0), 0)
        self.assertEqual(seen.get('request_limit_receipts', 0), 0)
        for line in [line for line in list(SERVER.lines) if not line.startswith('Picked up ')][1:]:  # everything written so far, including the lines of the wait above
            for secret in ('127.', 'steady_user', 'ghost_user', PASSWORD, 'an_over_long'):
                self.assertNotIn(secret, line, 'the log must hold no address, user name or secret: ' + line[:120])
        for line in lines:
            self.assertTrue(all(isinstance(value, int) for part in ('events', 'responses', 'gauges') for value in line[part].values()), line)

    def test_07_the_running_build_is_this_release(self):
        status, data, _ = SERVER.call('GET', '/api/health')
        self.assertEqual((status, data['version'], data['production_ready']), (200, VERSION, False))

    def test_08_what_has_not_been_reported_yet_is_written_when_the_server_stops(self):
        """The timer reports once a minute; the last period before a stop (a deploy, a restart) must not be lost. The test starts right after
        a timer line, so that the next one is a minute away, and then stops the server: it stops the shared server, so it has to be the last
        test. It counts refused receipt checks, which nothing earlier in this module refuses, so that no earlier flood can be mistaken for it."""
        def lines():
            return [json.loads(line) for line in list(SERVER.lines) if line.startswith('{"event":"availability"')]

        def refused_receipt_checks():
            return sum(line['events'].get('request_limit_receipts', 0) for line in lines())

        def refuse_one(number):
            """One address checks 31 receipts: 30 are answered, the 31st is refused."""
            source = peer(15, number)
            status, session = SERVER.visit(source)
            self.assertEqual(status, 200)
            statuses = []
            for _ in range(31):
                token = base64.urlsafe_b64encode(os.urandom(32)).rstrip(b'=').decode()
                statuses.append(SERVER.call('POST', '/api/account-deletion/status', {'receipt_token': token}, session, source)[0])
            self.assertEqual((statuses.count(404), statuses.count(429)), (30, 1))

        self.assertEqual(refused_receipt_checks(), 0, 'nothing earlier in this module refused a receipt check')
        refuse_one(1)
        deadline = time.time() + 150
        while refused_receipt_checks() < 1 and time.time() < deadline:
            time.sleep(0.5)
        self.assertEqual(refused_receipt_checks(), 1, 'the timer reported the first refusal (and with it everything that was pending before)')
        known = len(lines())
        refuse_one(2)
        started = time.time()
        SERVER.stop()  # SIGTERM: the shutdown hook closes the server, which writes whatever has not been reported yet
        deadline = time.time() + 10
        while len(lines()) == known and time.time() < deadline:
            time.sleep(0.2)
        self.assertEqual(len(lines()), known + 1, 'one last line was written when the server stopped')
        self.assertLess(time.time() - started, 30, 'it came from the stop, not from the timer a minute later')
        last = lines()[-1]
        self.assertEqual(last['events'].get('request_limit_receipts'), 1, 'the refusal that came after the timer line is in the line the stop wrote')
        self.assertEqual(refused_receipt_checks(), 2, 'both refusals were reported once: one by the timer, one by the stop; none lost, none twice')
        # The earlier tests filled the receipt table and the anonymous-session table, so the one new address in refuse_one(2) also pushed
        # out the oldest receipt identity and the oldest anonymous session. That is table pressure, not a refusal, and it is one each.
        pressure = {'limit_entries_evicted_receipts', 'limit_entries_evicted_general', 'anonymous_sessions_dropped'}
        others = {name: count for name, count in last['events'].items() if name != 'request_limit_receipts'}
        self.assertTrue(set(others) <= pressure and all(count == 1 for count in others.values()),
                        'nothing but one receipt refusal and at most one pushed-out entry per table: %r' % (others,))
        self.assertEqual(last['responses'], {'200': 1, '404': 30, '429': 1})
        self.assertIsNotNone(SERVER.process.returncode, 'the server process has exited')


def main():
    global SERVER
    jar = ROOT / ('build/tax-platform-startup-%s.jar' % VERSION)
    started = time.time()
    with tempfile.TemporaryDirectory(prefix='tax-request-limits-') as folder:
        SERVER = Server(Path(folder) / 'data')
        try:
            result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(RequestLimitsHttp))
        finally:
            SERVER.stop()
    report = {'request_limit_http_groups': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'skipped': len(result.skipped), 'jar_sha256': hashlib.sha256(jar.read_bytes()).hexdigest(), 'storage_profile': 'local',
              'real_http': True, 'shipped_table_sizes': SHIPPED,
              'distinct_source_addresses': {'page_requests': PAGE_ADDRESSES, 'sign_ins': SIGN_IN_ADDRESSES, 'receipt_checks': RECEIPT_ADDRESSES},
              'synthetic_data_only': True, 'production_capacity_measured': False, 'tax_approval': False,
              'source_inputs': {'test_request_limits.py': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}}
    # The stored file holds nothing that changes from run to run (no timing, no time of day), so that running this suite in an extracted
    # package leaves every shipped file byte-identical and `manage.py verify` keeps passing. How long it took is printed, not stored.
    (ROOT / 'build' / 'request_limit_local_http_test_results.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))
    print('elapsed: %d s' % round(time.time() - started))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
