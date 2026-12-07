#!/usr/bin/env python3
"""Real HTTP checks of which client address the abuse limiters count a request under, with the server in both of its modes:
direct on loopback, and behind a trusted reverse proxy (--public-origin). Each test uses its own peer address (Linux loopback
127.0.1.N) and its own visitor addresses, so the 15-minute and 1-minute windows of one test never touch another.

Synthetic data only. These tests cannot approve tax output, enable a live service or prove production capacity."""
from pathlib import Path
import hashlib, http.client, json, queue, socket, subprocess, sys, tempfile, threading, unittest

ROOT = Path(__file__).resolve().parent
PUBLIC_HOST = 'taxdesk.example.test'
PUBLIC_ORIGIN = 'https://' + PUBLIC_HOST
DIRECT = PROXIED = None


def free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


class Node:
    """One real server process and a raw HTTP client that may send any header, including the same header twice."""

    def __init__(self, directory, proxy):
        self.proxy = proxy
        self.port = free_port()
        self.authority = PUBLIC_HOST if proxy else '127.0.0.1:%d' % self.port
        self.origin = PUBLIC_ORIGIN if proxy else 'http://' + self.authority
        self.cookie = ('__Host-' if proxy else '') + 'tax_startup_session'
        command = [sys.executable, str(ROOT / 'run.py'), '--port', str(self.port), '--data-dir', str(directory)]
        if proxy:
            command += ['--public-origin', PUBLIC_ORIGIN]
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT)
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

    def call(self, method, path, body=None, headers=(), session=None, peer='127.0.0.1', host=None, origin=None):
        """(status, parsed JSON or None, Set-Cookie). `peer` is the address the server sees the connection come from."""
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=20, source_address=(peer, 0))
        try:
            connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            connection.putheader('Host', host or self.authority)
            if session:
                connection.putheader('Cookie', self.cookie + '=' + session['token'])
            data = None
            if method == 'POST':
                data = json.dumps(body or {}).encode()
                connection.putheader('Origin', origin or self.origin)
                connection.putheader('Content-Type', 'application/json')
                connection.putheader('Content-Length', str(len(data)))
                if session:
                    connection.putheader('X-CSRF-Token', session['csrf'])
            for name, value in headers:
                connection.putheader(name, value)
            connection.endheaders(data)
            response = connection.getresponse()
            raw = response.read()
            parsed = json.loads(raw) if 'json' in (response.getheader('Content-Type') or '') else None
            return response.status, parsed, response.getheader('Set-Cookie')
        finally:
            connection.close()

    def session(self, peer, headers=()):
        status, data, cookie = self.call('GET', '/api/bootstrap', headers=headers, peer=peer)
        assert status == 200, status
        return {'token': cookie.split(';', 1)[0].split('=', 1)[1], 'csrf': data['csrf_token']}

    def attempts(self, session, peer, headers_for, count):
        """`count` sign-in attempts that fail validation cheaply (no password), each counted by the login limiter."""
        return [self.call('POST', '/api/login', {'username': 'probe_%d' % i}, headers_for(i), session, peer)[0] for i in range(count)]


def real(value):
    return lambda i: [('X-Real-IP', value(i) if callable(value) else value)]


class ClientAddressHttp(unittest.TestCase):
    def assert_limit_after_thirty(self, statuses):
        self.assertEqual(statuses[:30], [400] * 30, 'the first 30 attempts are answered normally (a missing password is a 400)')
        self.assertEqual(statuses[30:], [429] * (len(statuses) - 30), 'the 31st attempt in 15 minutes is refused')

    def test_01_direct_mode_ignores_the_header_so_a_browser_cannot_pick_its_own_bucket(self):
        peer = '127.0.1.1'
        session = DIRECT.session(peer)
        statuses = DIRECT.attempts(session, peer, real(lambda i: '203.0.113.%d' % (10 + i)), 31)
        self.assert_limit_after_thirty(statuses)

    def test_02_direct_mode_still_separates_different_peers(self):
        first, second = '127.0.1.2', '127.0.1.3'
        self.assert_limit_after_thirty(DIRECT.attempts(DIRECT.session(first), first, lambda i: [], 31))
        self.assertEqual(DIRECT.attempts(DIRECT.session(second), second, lambda i: [], 1), [400])

    def test_03_direct_mode_anonymous_requests_ignore_both_proxy_headers(self):
        peer = '127.0.1.4'
        headers = lambda i: [('X-Real-IP', '198.51.100.%d' % (1 + i % 250)), ('X-Forwarded-For', '192.0.2.%d' % (1 + i % 250))]
        statuses = [DIRECT.call('GET', '/api/bootstrap', headers=headers(i), peer=peer)[0] for i in range(181)]
        self.assertEqual(statuses[:180], [200] * 180)
        self.assertEqual(statuses[180], 429)

    def test_04_behind_the_proxy_each_visitor_has_a_login_bucket_of_their_own(self):
        proxy_peer = '127.0.1.5'
        first, second = '203.0.113.10', '203.0.113.11'
        self.assert_limit_after_thirty(PROXIED.attempts(PROXIED.session(proxy_peer, real(first)(0)), proxy_peer, real(first), 31))
        self.assertEqual(PROXIED.attempts(PROXIED.session(proxy_peer, real(second)(0)), proxy_peer, real(second), 30), [400] * 30)
        self.assertEqual(PROXIED.attempts(PROXIED.session(proxy_peer, real(first)(0)), proxy_peer, real(first), 1), [429], 'the first visitor stays limited')

    def test_05_behind_the_proxy_ipv6_visitors_share_a_bucket_per_64_and_mapped_ipv4_is_the_ipv4_visitor(self):
        peer = '127.0.1.6'
        inside = lambda i: '2401:4900:1c2a:3b00::%x' % (i + 1)
        self.assert_limit_after_thirty(PROXIED.attempts(PROXIED.session(peer, real(inside)(0)), peer, real(inside), 31))
        neighbour = real('2401:4900:1c2a:3b01::1')
        self.assertEqual(PROXIED.attempts(PROXIED.session(peer, neighbour(0)), peer, neighbour, 30), [400] * 30, 'the next /64 is another visitor')
        both = lambda i: [('X-Real-IP', '::ffff:203.0.113.77' if i % 2 else '203.0.113.77')]
        self.assert_limit_after_thirty(PROXIED.attempts(PROXIED.session(peer, both(0)), peer, both, 31))

    def test_06_behind_the_proxy_a_missing_malformed_or_repeated_header_falls_back_to_one_shared_bucket(self):
        peer = '127.0.1.7'
        shapes = [lambda i: [], real('abc'), real('1.2.3'), real('203.0.113.9:80'), real('[::1]'), real('localhost'), real('::1%eth0'),
                  lambda i: [('X-Real-IP', '203.0.113.20'), ('X-Real-IP', '203.0.113.21')],
                  lambda i: [('X-Forwarded-For', '203.0.113.%d' % (30 + i))], lambda i: [('Forwarded', 'for=203.0.113.%d' % (30 + i))]]
        session = PROXIED.session(peer)
        statuses = [PROXIED.call('POST', '/api/login', {'username': 'probe_%d' % i}, shapes[i % len(shapes)](i), session, peer)[0] for i in range(31)]
        self.assert_limit_after_thirty(statuses)
        visitor = real('203.0.113.99')
        self.assertEqual(PROXIED.attempts(PROXIED.session(peer, visitor(0)), peer, visitor, 1), [400], 'a well-formed visitor address is still counted separately')

    def test_07_behind_the_proxy_anonymous_requests_are_counted_per_visitor(self):
        peer = '127.0.1.8'
        first, second = real('203.0.113.50'), real('203.0.113.51')
        statuses = [PROXIED.call('GET', '/api/bootstrap', headers=first(i), peer=peer)[0] for i in range(181)]
        self.assertEqual(statuses[:180], [200] * 180)
        self.assertEqual(statuses[180], 429)
        self.assertEqual(PROXIED.call('GET', '/api/bootstrap', headers=second(0), peer=peer)[0], 200)

    def test_08_the_header_changes_neither_host_origin_nor_csrf_rules(self):
        peer = '127.0.1.9'
        visitor = real('203.0.113.60')
        PROXIED.call('GET', '/api/bootstrap', headers=visitor(0), peer=peer, host='wrong.invalid')
        self.assertEqual(PROXIED.call('GET', '/api/bootstrap', headers=visitor(0), peer=peer, host='wrong.invalid')[0], 421)
        session = PROXIED.session(peer, visitor(0))
        self.assertEqual(PROXIED.call('POST', '/api/login', {'username': 'probe_1'}, visitor(0), session, peer, origin='https://wrong.invalid')[0], 403)
        self.assertEqual(PROXIED.call('POST', '/api/login', {'username': 'probe_1'}, visitor(0), dict(session, csrf='wrong'), peer)[0], 403)
        self.assertEqual(PROXIED.call('GET', '/api/health', headers=visitor(0), peer=peer)[1]['version'], '5.5.0')


def main():
    global DIRECT, PROXIED
    jar = ROOT / 'build/tax-platform-startup-5.5.0.jar'
    with tempfile.TemporaryDirectory(prefix='tax-client-address-') as folder:
        DIRECT, PROXIED = Node(Path(folder) / 'direct', False), Node(Path(folder) / 'proxied', True)
        try:
            result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ClientAddressHttp))
        finally:
            DIRECT.stop()
            PROXIED.stop()
    report = {'client_address_http_groups': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'skipped': len(result.skipped), 'jar_sha256': hashlib.sha256(jar.read_bytes()).hexdigest(), 'storage_profile': 'local',
              'real_http': True, 'both_modes_tested': ['direct_loopback', 'trusted_proxy_public_origin'], 'synthetic_data_only': True,
              'production_capacity_measured': False, 'tax_approval': False,
              'source_inputs': {'test_client_address.py': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}}
    (ROOT / 'build' / 'client_address_local_http_test_results.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
