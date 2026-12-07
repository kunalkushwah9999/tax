#!/usr/bin/env python3
"""Real HTTP checks of the session limits with the shipped defaults (500 anonymous sessions, 1,000 signed-in sessions), on a real
server process. A crowd of 1,100 page views, more than the single limit of 1,000 that 5.3.1 had, arrives from ten addresses (Linux
loopback 127.0.2.N stands in for different visitors) while three people are already signed in.

What this proves: nobody is refused while the anonymous table overflows, the table keeps exactly the newest 500, people who were
signed in before the crowd are untouched, and a visitor whose page was dropped can reload it and sign up in the middle of the crowd.
What it does not prove: the signed-in limit over HTTP (reaching 1,000 signed-in sessions takes 1,000 password hashes and 34 source
addresses; SessionCapacityTests proves that rule with small limits), a crowd from one address (the per-address request limit is
tested in test_client_address.py), production capacity, or anything about tax output.

Synthetic data only."""
from pathlib import Path
import hashlib, http.client, json, queue, socket, subprocess, sys, tempfile, threading, unittest, uuid

ROOT = Path(__file__).resolve().parent
PASSWORD = 'Sample-' + uuid.uuid4().hex
ANONYMOUS_LIMIT = 500
FLOOD = 1100              # page views; 5.3.1 refused the 1,001st visitor
FLOOD_PEERS = 10          # 127.0.2.1-10: 110 page views each, under the 180 requests per minute one address may make
PROBE_PEERS = 20          # 127.0.4.1-20: 55 probes each (a probe with a dropped session counts against its address)
SERVER = None


def free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


class Server:
    """One real server process (direct on loopback, shipped defaults) and a raw HTTP client that picks its source address."""

    def __init__(self, directory):
        self.port = free_port()
        self.authority = '127.0.0.1:%d' % self.port
        self.origin = 'http://' + self.authority
        self.cookie = 'tax_startup_session'
        self.process = subprocess.Popen([sys.executable, str(ROOT / 'run.py'), '--port', str(self.port), '--data-dir', str(directory)],
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT)
        ready = queue.Queue()

        def read():
            for line in self.process.stdout:
                if line.startswith('STARTUP_URL='):
                    ready.put(line.strip())

        threading.Thread(target=read, daemon=True).start()
        ready.get(timeout=30)

    def stop(self):
        self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)

    def call(self, method, path, body=None, session=None, peer='127.0.0.1'):
        """(status, parsed JSON or None, Set-Cookie). `peer` is the address the server sees the connection come from."""
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30, source_address=(peer, 0))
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

    def visit(self, peer, stale=None):
        """A page view. Returns (status, session or None); `stale` is a dropped session's cookie that the browser still sends."""
        status, data, cookie = self.call('GET', '/api/bootstrap', session=stale, peer=peer)
        if status != 200:
            return status, None
        return status, {'token': cookie.split(';', 1)[0].split('=', 1)[1], 'csrf': data['csrf_token']}

    def alive(self, session, peer):
        """An anonymous session is alive when a write request passes the session check; a dropped one gets 401 SESSION_REQUIRED."""
        status, data, _ = self.call('POST', '/api/form-guide', {}, session, peer)
        if status == 401:
            assert data['status'] == 'SESSION_REQUIRED', data
            return False
        assert status in (200, 400), (status, data)
        return True

    def signed_in(self, session, peer):
        status, data, _ = self.call('GET', '/api/security', None, session, peer)
        if status == 401:
            assert data['status'] == 'LOGIN_REQUIRED', data
            return False
        assert status == 200, (status, data)
        return True

    def register(self, session, name, peer):
        status, data, cookie = self.call('POST', '/api/register', {'username': name, 'display_name': 'Sample ' + name, 'password': PASSWORD}, session, peer)
        if status != 200:
            return status, data, None
        return status, data, {'token': cookie.split(';', 1)[0].split('=', 1)[1], 'csrf': data['csrf_token']}


class SessionCapacityHttp(unittest.TestCase):
    """The tests share one crowd, so they are numbered: they must run in this order."""

    @classmethod
    def setUpClass(cls):
        cls.people = []
        for i in range(3):
            peer = '127.0.3.%d' % (i + 1)
            status, session = SERVER.visit(peer)
            assert status == 200, status
            status, data, signed = SERVER.register(session, 'early_%d' % i, peer)
            assert status == 200, (status, data)
            cls.people.append((peer, signed))
        cls.statuses, cls.crowd = [], []
        for i in range(FLOOD):
            status, session = SERVER.visit('127.0.2.%d' % (1 + i % FLOOD_PEERS))
            cls.statuses.append(status)
            cls.crowd.append(session)

    def test_01_nobody_is_refused_while_the_anonymous_table_overflows(self):
        self.assertEqual(len(self.statuses), FLOOD)
        self.assertEqual(sorted(set(self.statuses)), [200], 'every page view was answered; none got 503 SESSION_CAPACITY')

    def test_02_exactly_the_newest_500_anonymous_sessions_are_kept(self):
        alive = [SERVER.alive(session, '127.0.4.%d' % (1 + i % PROBE_PEERS)) for i, session in enumerate(self.crowd)]
        kept = [i for i, still_there in enumerate(alive) if still_there]
        # the sessions still working, by the order in which their page views arrived: exactly the last 500, nothing older
        self.assertEqual((len(kept), kept[:1], kept[-1:]), (ANONYMOUS_LIMIT, [FLOOD - ANONYMOUS_LIMIT], [FLOOD - 1]), 'sessions kept: count, first, last')
        self.assertEqual(kept, list(range(FLOOD - ANONYMOUS_LIMIT, FLOOD)), 'the oldest 600 were dropped and the newest 500 are all kept')

    def test_03_people_who_signed_in_before_the_crowd_are_untouched(self):
        for peer, session in self.people:
            self.assertTrue(SERVER.signed_in(session, peer), 'a signed-in session survived 1,100 page views')

    def test_04_a_visitor_whose_page_was_dropped_reloads_and_signs_up_in_the_middle_of_the_crowd(self):
        peer = '127.0.5.1'
        dropped = self.crowd[0]
        status, data, _ = SERVER.call('POST', '/api/login', {'username': 'nobody_here', 'password': PASSWORD}, dropped, peer)
        self.assertEqual((status, data['status']), (401, 'SESSION_REQUIRED'), 'the old page is told to reload')
        status, fresh = SERVER.visit(peer, stale=dropped)
        self.assertEqual(status, 200, 'the reload with the stale cookie gets a new session at once')
        self.assertNotEqual(fresh['token'], dropped['token'])
        status, data, newcomer = SERVER.register(fresh, 'newcomer_1', peer)
        self.assertEqual(status, 200, data)
        for i in range(120):
            self.assertEqual(SERVER.visit('127.0.6.%d' % (1 + i % 10))[0], 200)
        self.assertTrue(SERVER.signed_in(newcomer, peer), 'the new person is still signed in after 120 more page views')
        for person_peer, session in self.people:
            self.assertTrue(SERVER.signed_in(session, person_peer))

    def test_05_the_running_build_is_this_release(self):
        status, data, _ = SERVER.call('GET', '/api/health')
        self.assertEqual((status, data['version'], data['production_ready']), (200, '5.5.0', False))


def main():
    global SERVER
    jar = ROOT / 'build/tax-platform-startup-5.5.0.jar'
    with tempfile.TemporaryDirectory(prefix='tax-session-capacity-') as folder:
        SERVER = Server(Path(folder) / 'data')
        try:
            result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SessionCapacityHttp))
        finally:
            SERVER.stop()
    report = {'session_capacity_http_groups': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'skipped': len(result.skipped), 'jar_sha256': hashlib.sha256(jar.read_bytes()).hexdigest(), 'storage_profile': 'local',
              'real_http': True, 'default_limits': {'anonymous': ANONYMOUS_LIMIT, 'signed_in': 1000}, 'page_views_sent': FLOOD,
              'distinct_source_addresses': FLOOD_PEERS, 'signed_in_limit_reached_over_http': False,
              'synthetic_data_only': True, 'production_capacity_measured': False, 'tax_approval': False,
              'source_inputs': {'test_session_capacity.py': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}}
    (ROOT / 'build' / 'session_capacity_local_http_test_results.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
