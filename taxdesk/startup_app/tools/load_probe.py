#!/usr/bin/env python3
"""Local capacity probe for the TaxDesk starter server. Loopback only, synthetic data only.

It starts its own server from the packaged JAR on 127.0.0.1 with a throw-away data directory, drives it with simulated
clients and writes one JSON report. Source addresses 127.0.x.y stand in for different client IPs. There is deliberately
no option to aim it at another host.

What the numbers mean: this build, on this machine, with the load generator sharing the same CPUs. They show where the
limits are and what one request costs, so a hosting size can be reasoned about. They are NOT a 100,000-user claim, NOT a
production capacity figure (no TLS, no real network, no MySQL, one JVM) and NOT a security test. Nothing here approves tax
output or enables a live service.

Phases: static assets, public form guide, authenticated case writes, password hashing (register/login) and the ceilings
(login attempts behind one shared address, the same behind a trusted proxy, the session table with a crowd of page views, filling
the signed-in side with 1,000 sign-ups, the request-limit tables, idle connections, overload shedding). The request-limit scenarios
(`--only request_limits` runs just them) are written so that the same probe can be run against two builds: 5.4.0 kept one table of
2,048 identities that refused every newcomer once it was full and shared it between sign-ins and receipt checks; 5.5.0 keeps four
tables that forget the identity remembered longest.
"""
import argparse, base64, hashlib, http.client, json, os, platform, queue, random, re, shutil, socket, subprocess, sys, tempfile, threading, time, uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = 'Probe-' + uuid.uuid4().hex
PROXY_HOST = 'taxdesk.probe.invalid'
JAVA_OPTIONS = ''  # set from --heap-mb; the shipped cloud service unit starts the JVM with -Xmx256m
CLOCK_TICKS = os.sysconf('SC_CLK_TCK')


def log(message):
    print(message, file=sys.stderr, flush=True)


def percentile(sorted_values, q):
    """Nearest-rank percentile of an already sorted list; None for an empty list."""
    if not sorted_values:
        return None
    rank = max(1, -(-len(sorted_values) * q // 100))
    return sorted_values[int(rank) - 1]


def summarise(latencies_s):
    values = sorted(latencies_s)
    if not values:
        return {'count': 0}
    ms = lambda v: round(v * 1000, 2)
    return {'count': len(values), 'mean_ms': ms(sum(values) / len(values)), 'p50_ms': ms(percentile(values, 50)),
            'p90_ms': ms(percentile(values, 90)), 'p95_ms': ms(percentile(values, 95)),
            'p99_ms': ms(percentile(values, 99)), 'max_ms': ms(values[-1])}


def free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


def source_addresses_work():
    """True when this machine lets a client bind 127.0.x.y source addresses (so each simulated user can be its own IP)."""
    try:
        with socket.socket() as listener, socket.socket() as client:
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            client.bind(('127.0.7.7', 0))
            client.connect(listener.getsockname())
        return True
    except OSError:
        return False


def address(group, index):
    """A distinct 127.x.y.z client address for simulated user number `index` of a group (1..250 groups of 62,000)."""
    return '127.%d.%d.%d' % (group, 1 + index // 250, 1 + index % 250)


# ---------------------------------------------------------------------------------------------------------- the server
class Server:
    def __init__(self, proxy=False):
        self.port = free_port()
        self.proxy = proxy
        self.directory = tempfile.mkdtemp(prefix='load-probe-')
        self.process = None
        self.tail = []
        self.authority = PROXY_HOST if proxy else '127.0.0.1:%d' % self.port
        self.origin = ('https://' + PROXY_HOST) if proxy else 'http://' + self.authority
        self.cookie = ('__Host-' if proxy else '') + 'tax_startup_session'
        self.counter_lock = threading.Lock()
        self.counters = {'connections_opened': 0, 'stale_connection_retries': 0}

    def count(self, name):
        with self.counter_lock:
            self.counters[name] += 1

    def counted(self):
        with self.counter_lock:
            return dict(self.counters)

    def start(self):
        command = [sys.executable, str(ROOT / 'run.py'), '--port', str(self.port), '--data-dir', self.directory]
        if self.proxy:
            command += ['--public-origin', 'https://' + PROXY_HOST]
        env = dict(os.environ, JAVA_TOOL_OPTIONS=JAVA_OPTIONS)
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT, env=env)
        threading.Thread(target=self._drain, daemon=True).start()
        deadline = time.time() + 40
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError('The server exited early: ' + ' | '.join(self.tail[-5:]))
            try:
                status, _ = Client(self).request('GET', '/api/health')[:2]
                if status == 200:
                    return self
            except Exception:
                pass
            time.sleep(0.25)
        raise RuntimeError('The server did not answer health in 40 s: ' + ' | '.join(self.tail[-5:]))

    def _drain(self):
        for line in self.process.stdout:  # never let the pipe fill and stall the server
            self.tail = (self.tail + [line.strip()])[-20:]

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        shutil.rmtree(self.directory, ignore_errors=True)  # synthetic throw-away data only

    def vault_bytes(self):
        """Size of the encrypted local store file (the starter profile keeps everything in one file)."""
        return sum(path.stat().st_size for path in Path(self.directory).rglob('workspace.vault'))

    # process figures from /proc (Linux)
    def cpu_seconds(self):
        with open('/proc/%d/stat' % self.process.pid) as handle:
            fields = handle.read().rsplit(')', 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / CLOCK_TICKS

    def rss_mb(self):
        with open('/proc/%d/status' % self.process.pid) as handle:
            for line in handle:
                if line.startswith('VmRSS:'):
                    return round(int(line.split()[1]) / 1024, 1)
        return None

    def threads(self):
        with open('/proc/%d/status' % self.process.pid) as handle:
            for line in handle:
                if line.startswith('Threads:'):
                    return int(line.split()[1])
        return None


# ------------------------------------------------------------------------------------------------------ a simulated user
class Client:
    """One simulated browser: cookie, CSRF token, optional client address and proxy header.

    `keep_alive=True` keeps one connection open between requests (a browser talking to the server directly, or a proxy with
    an upstream keep-alive pool). `keep_alive=False` opens a new connection per request and closes it after the answer,
    which is what Nginx does with the shipped configuration (no `upstream` block, so no connection pool).

    A reused connection that the server closed while it was idle fails before any answer arrives. Browsers and HTTP client
    libraries retry that once on a fresh connection, so does this client when `retry_stale` is true; the retry is counted
    (`stale_connection_retries`) and never hidden."""

    def __init__(self, server, source_ip=None, real_ip=None, keep_alive=True, retry_stale=True, timeout=20):
        self.server = server
        self.timeout = timeout
        self.source_ip = source_ip
        self.real_ip = real_ip
        self.keep_alive = keep_alive
        self.retry_stale = retry_stale
        self.cookie_value = None
        self.csrf = ''
        self.connection = None
        self.reused = False
        self.transport_error = None

    def _connect(self):
        self.connection = http.client.HTTPConnection('127.0.0.1', self.server.port, timeout=self.timeout,
                                                     source_address=(self.source_ip, 0) if self.source_ip else None)
        self.reused = False
        self.server.count('connections_opened')

    def request(self, method, path, body=None, extra=None, raw=None):
        """(status, parsed JSON or None, seconds). Status 0 means the connection failed (reset, refused or timed out).
        `raw` replaces the JSON body (the logout route insists on an empty one)."""
        headers = {'Host': self.server.authority}
        if self.real_ip:
            headers['X-Real-IP'] = self.real_ip
        if self.cookie_value:
            headers['Cookie'] = self.server.cookie + '=' + self.cookie_value
        data = None
        if method == 'POST':
            headers.update({'Origin': self.server.origin, 'X-CSRF-Token': self.csrf, 'Content-Type': 'application/json'})
            data = raw if raw is not None else json.dumps(body if body is not None else {}).encode()
        headers.update(extra or {})
        started = time.perf_counter()
        for attempt in (1, 2):
            if self.connection is None or self.connection.sock is None:
                self._connect()
            was_reused = self.reused
            try:
                self.connection.request(method, path, data, headers)
                response = self.connection.getresponse()
            except (OSError, http.client.HTTPException) as error:
                self.transport_error = type(error).__name__
                self.close()
                if attempt == 1 and was_reused and self.retry_stale and isinstance(error, ConnectionError):
                    self.server.count('stale_connection_retries')
                    continue
                return 0, None, time.perf_counter() - started
            try:
                answer = response.read()
                for header in response.msg.get_all('Set-Cookie') or []:
                    name, _, rest = header.partition('=')
                    if name == self.server.cookie:
                        self.cookie_value = rest.split(';', 1)[0]
                parsed = json.loads(answer) if 'json' in (response.getheader('Content-Type') or '') else None
            except (OSError, http.client.HTTPException, ValueError) as error:
                self.transport_error = type(error).__name__
                self.close()
                return 0, None, time.perf_counter() - started
            seconds = time.perf_counter() - started
            if self.keep_alive and not response.will_close:
                self.reused = True
            else:
                self.close()
            return response.status, parsed, seconds

    def close(self):
        if self.connection is not None:
            try:
                self.connection.close()
            finally:
                self.connection = None
                self.reused = False

    def bootstrap(self):
        status, data, _ = self.request('GET', '/api/bootstrap')
        if status == 200:
            self.csrf = data['csrf_token']
        return status, data

    def register(self, name):
        self.bootstrap()
        status, data, seconds = self.request('POST', '/api/register', {'username': name, 'display_name': 'Probe ' + name, 'password': PASSWORD})
        if status == 200:
            self.csrf = data['csrf_token']
        return status, data, seconds

    def login(self, name):
        self.bootstrap()
        status, data, seconds = self.request('POST', '/api/login', {'username': name, 'password': PASSWORD})
        if status == 200:
            self.csrf = data['csrf_token']
        return status, data, seconds


# ------------------------------------------------------------------------------------------------------- load patterns
class Tally:
    """Thread-safe collection of results for one measured step."""

    def __init__(self):
        self.lock = threading.Lock()
        self.latencies = []
        self.status = {}
        self.errors = {}

    def add(self, status, seconds, error=None):
        with self.lock:
            self.status[status] = self.status.get(status, 0) + 1
            if status == 200:
                self.latencies.append(seconds)
            if status == 0:
                self.errors[error or 'unknown'] = self.errors.get(error or 'unknown', 0) + 1


def measured(server, fn, seconds):
    """Run `fn(deadline, tally)` (which starts its own threads) and add server and generator CPU, memory and rate."""
    tally = Tally()
    cpu0, mine0, started, counters0 = server.cpu_seconds(), time.process_time(), time.perf_counter(), server.counted()
    fn(started + seconds, tally)
    elapsed = time.perf_counter() - started
    cpu = server.cpu_seconds() - cpu0
    counters = server.counted()
    total = sum(tally.status.values())
    result = {'seconds': round(elapsed, 2), 'requests': total, 'requests_per_second': round(total / elapsed, 1),
              'status': {str(k): v for k, v in sorted(tally.status.items())}, 'transport_errors': tally.errors,
              'client_connections_opened': counters['connections_opened'] - counters0['connections_opened'],
              'stale_connection_retries': counters['stale_connection_retries'] - counters0['stale_connection_retries'],
              'latency_of_successful_requests': summarise(tally.latencies),
              'server_cpu_seconds': round(cpu, 2), 'server_cores_busy': round(cpu / elapsed, 2),
              'server_cpu_ms_per_request': round(cpu * 1000 / total, 3) if total else None,
              'load_generator_cores_busy': round((time.process_time() - mine0) / elapsed, 2),
              'server_rss_mb': server.rss_mb(), 'server_threads': server.threads()}
    return result


def closed_loop(workers, make_client, action):
    """`workers` threads, each sending the next request as soon as the last one is answered, until the deadline."""

    def run(deadline, tally):
        def work(index):
            client = make_client(index)
            while time.perf_counter() < deadline:
                status, seconds = action(client, index)
                tally.add(status, seconds, client.transport_error if status == 0 else None)
            client.close()

        threads = [threading.Thread(target=work, args=(i,)) for i in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    return run


def paced(clients, rate_per_second, action):
    """Each client sends `rate_per_second` requests per second on a fixed schedule (open loop). Latency is measured from
    the moment a request was DUE, so a slow server cannot hide its queueing by slowing the generator down."""

    def run(deadline, tally):
        def work(index):
            client = clients[index]
            due = time.perf_counter() + random.Random(index).random() / rate_per_second
            while due < deadline:
                wait = due - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
                status, seconds = action(client, index)
                tally.add(status, (time.perf_counter() - due) if status == 200 else seconds,
                          client.transport_error if status == 0 else None)
                due += 1.0 / rate_per_second

        threads = [threading.Thread(target=work, args=(i,)) for i in range(len(clients))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    return run


def in_batches(items, size, fn):
    """Run fn(item) for every item with at most `size` in flight (keeps connection bursts under the listen backlog)."""
    work = queue.Queue()
    for item in items:
        work.put(item)

    def worker():
        while True:
            try:
                item = work.get_nowait()
            except queue.Empty:
                return
            fn(item)

    threads = [threading.Thread(target=worker) for _ in range(size)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


# ---------------------------------------------------------------------------------------------------------------- phases
def random_facts(catalog, rng):
    return {fact['key']: rng.choice([option['value'] for option in fact['options']]) for fact in catalog['facts']}


MODES = (('connection_per_request', False), ('keep_alive', True))


def phase_static(server, seconds, levels):
    result = {}
    for mode, keep_alive in MODES:
        steps = {}
        for workers in levels:
            log('  static assets, %d connections, %s' % (workers, mode))
            steps[str(workers)] = measured(server, closed_loop(
                workers, lambda i: Client(server, source_ip=address(20, i), keep_alive=keep_alive),
                lambda client, i: client.request('GET', '/app.js')[::2]), seconds)
        result[mode] = steps
    return result


def phase_public_guide(server, seconds, user_levels, per_user_rate, catalog, sessions):
    rng = random.Random(20261112)
    bodies = [{'facts': random_facts(catalog, rng)} for _ in range(64)]
    result = {}
    for mode, keep_alive in MODES:
        steps = {}
        for users in user_levels:
            log('  public form guide, %d users at %.1f requests/s each, %s' % (users, per_user_rate, mode))
            clients = sessions[:users]
            for client in clients:
                client.keep_alive = keep_alive
                client.close()
            step = measured(server, paced(clients, per_user_rate,
                                          lambda client, i: client.request('POST', '/api/form-guide', bodies[i % 64])[::2]), seconds)
            step['offered_requests_per_second'] = round(users * per_user_rate, 1)
            steps[str(users)] = step
            for client in clients:
                client.close()  # never carry idle connections into the next step
        result[mode] = steps
    return result


def phase_accounts(server, count):
    """Register `count` users (each from its own address, so the per-address limit is not what is measured)."""
    log('  registering %d accounts' % count)
    names = ['probe_%03d_%s' % (i, uuid.uuid4().hex[:6]) for i in range(count)]
    clients = [Client(server, source_ip=address(10, i), keep_alive=False) for i in range(count)]
    tally = Tally()
    cpu0 = server.cpu_seconds()
    started = time.perf_counter()

    def register(i):
        status, _, seconds = clients[i].register(names[i])
        tally.add(status, seconds, clients[i].transport_error if status == 0 else None)

    in_batches(range(count), 2, register)
    elapsed = time.perf_counter() - started
    result = {'accounts': count, 'seconds': round(elapsed, 1), 'status': {str(k): v for k, v in sorted(tally.status.items())},
              'registration_latency': summarise(tally.latencies),
              'server_cpu_ms_per_registration': round((server.cpu_seconds() - cpu0) * 1000 / count, 1)}
    return names, clients, result


def phase_logins(server, names, levels):
    steps = {}
    for concurrency in levels:
        log('  logins, %d at a time' % concurrency)
        clients = [Client(server, source_ip=address(11, i), keep_alive=False) for i in range(len(names))]
        tally = Tally()
        cpu0 = server.cpu_seconds()
        started = time.perf_counter()

        def login(i):
            status, _, seconds = clients[i].login(names[i])
            tally.add(status, seconds, clients[i].transport_error if status == 0 else None)
            if status == 200:
                clients[i].request('POST', '/api/logout', raw=b'')  # free the session slot; not part of the timing

        in_batches(range(len(names)), concurrency, login)
        elapsed = time.perf_counter() - started
        cpu = server.cpu_seconds() - cpu0
        done = sum(tally.status.values())
        steps[str(concurrency)] = {'logins': done, 'seconds': round(elapsed, 2), 'logins_per_second': round(done / elapsed, 1),
                                   'status': {str(k): v for k, v in sorted(tally.status.items())},
                                   'login_latency': summarise(tally.latencies),
                                   'server_cpu_ms_per_login': round(cpu * 1000 / done, 1) if done else None,
                                   'server_cores_busy': round(cpu / elapsed, 2)}
        for client in clients:
            client.close()
    return steps


def make_save(case_of, catalog, rng):
    """One 'save' of ITR-form declarations: GET the case revision, then POST the declarations (one write)."""

    def save(client, index):
        case = case_of(client)
        status, row, first = client.request('GET', '/api/cases/' + case)
        if status != 200:
            return status, first
        body = {'request_id': str(uuid.uuid4()), 'expected_revision': row['revision'], 'period': catalog['period'],
                'facts': random_facts(catalog, rng), 'facts_reviewed': True}
        status, _, second = client.request('POST', '/api/cases/%s/form-eligibility' % case, body)
        return status, first + second

    return save


def phase_case_writes(server, users, seconds, levels, catalog):
    """Authenticated users saving ITR-form declarations, first on a small store and then on the full one."""
    by_user = {}

    def prepare(user):
        status, data, _ = user.request('POST', '/api/cases', {'title': 'Probe preparation', 'request_id': str(uuid.uuid4())})
        if status == 200:
            by_user[id(user)] = data['id']

    save = make_save(lambda client: by_user[id(client)], catalog, random.Random(7))
    in_batches(users[:8], 4, prepare)  # a small store first, so the same 8 users can be measured again on a bigger one
    steps = {}
    log('  case writes, 8 users on a small store (8 cases)')
    steps['8_users_small_store'] = measured(server, paced(users[:8], 1.0, save), seconds)
    steps['8_users_small_store']['vault_file_bytes'] = server.vault_bytes()
    in_batches(users[8:], 4, prepare)
    if len(by_user) != len(users):
        return {'error': 'Only %d of %d probe users could create a case.' % (len(by_user), len(users)), 'small_store': steps}
    for count in levels:
        log('  case writes, %d users, one save (read + write) per second each, %d cases stored' % (count, len(users)))
        steps['%d_users_%d_cases' % (count, len(users))] = measured(server, paced(users[:count], 1.0, save), seconds)
        steps['%d_users_%d_cases' % (count, len(users))]['vault_file_bytes'] = server.vault_bytes()
    return steps


def phase_growth(seconds, quick):
    """How the cost of one save changes as the local store fills (the starter profile rewrites its whole encrypted file on
    every write). A fresh server; 8 users save once a second while the number of stored cases is raised in steps."""
    server = Server().start()
    try:
        count = 16 if quick else 40
        sizes = [16, 48] if quick else [40, 200, 600]
        catalog = Client(server, keep_alive=False).request('GET', '/api/form-guide')[1]
        names, users, registered = phase_accounts(server, count)
        cases = {id(user): [] for user in users}
        stored = 0

        def grow(target):
            nonlocal stored
            while stored < target:
                user = users[stored % len(users)]
                status, data, _ = user.request('POST', '/api/cases', {'title': 'Probe preparation', 'request_id': str(uuid.uuid4())})
                if status != 200:
                    return False
                cases[id(user)].append(data['id'])
                stored += 1
            return True

        save = make_save(lambda client: cases[id(client)][0], catalog, random.Random(11))
        steps = {}
        for size in sizes:
            log('  store growth, raising the store to %d cases' % size)
            started = time.perf_counter()
            if not grow(size):
                steps[str(size)] = {'error': 'Case creation stopped before %d cases.' % size}
                break
            built = time.perf_counter() - started
            log('  store growth, 8 users saving once a second on %d cases' % size)
            step = measured(server, paced(users[:8], 1.0, save), seconds)
            step.update({'cases_stored': size, 'vault_file_bytes': server.vault_bytes(), 'seconds_spent_raising_the_store': round(built, 1)})
            steps[str(size)] = step
        return steps
    finally:
        server.stop()


def attempts_until_refused(server, count, make_client, prefix):
    """`count` sign-ups one after another; report how many were accepted and which attempt was the first one refused."""
    outcomes = []
    for i in range(count):
        outcomes.append(make_client(i).register('%s_%02d_%s' % (prefix, i, uuid.uuid4().hex[:6]))[0])
    first = next((i + 1 for i, status in enumerate(outcomes) if status == 429), None)
    return {'attempts': len(outcomes), 'succeeded': outcomes.count(200), 'first_rejected_attempt': first,
            'statuses': {str(s): outcomes.count(s) for s in sorted(set(outcomes))}}


def receipt_check(server, source):
    """One visitor from its own address: a page view, then a check of a receipt that does not exist (404 when it is answered)."""
    client = Client(server, source_ip=source, keep_alive=False)
    status, _ = client.bootstrap()
    if status != 200:
        return ('page view', status, None)
    token = base64.urlsafe_b64encode(os.urandom(32)).rstrip(b'=').decode()
    status, data, _ = client.request('POST', '/api/account-deletion/status', {'receipt_token': token})
    return ('receipt check', status, (data or {}).get('status'))


def phase_request_limits(quick):
    """The request-limit tables under a crowd. Every scenario has a fresh server. Source addresses stand in for different visitors.

    page_requests_*: that many distinct addresses each send one page request inside one minute, then a new visitor opens the page.
    invalid_user_name_flood: 75 addresses send 30 sign-in attempts each with 30 different invalid user names (cheap: nothing is
      hashed), then a registered person signs in from a new address. 5.4.0 refused that sign-in; the attempts filled its one table.
    receipt_checks_then_sign_in: 2,700 distinct addresses check a receipt (900 a minute, so the page-request table never fills), then
      a registered person signs in from a new address. 5.4.0 kept receipt checks in the sign-in table, so this refused the sign-in."""
    result = {}

    def page_requests(total, group):
        server = Server().start()
        try:
            log('  request-limit tables: %d distinct addresses, one page request each' % total)
            statuses = [0] * total

            def hit(i):
                statuses[i] = Client(server, source_ip=address(group, i), keep_alive=False).request('GET', '/api/health')[0]

            filled_at = time.perf_counter()
            in_batches(range(total), 8, hit)
            filled_seconds = time.perf_counter() - filled_at
            visitor = Client(server, source_ip=address(group + 1, 1), keep_alive=False)
            status, data = visitor.bootstrap()
            refused = {'status': status, 'code': (data or {}).get('status')}
            waited = 0.0
            while status == 429 and waited < 90:
                time.sleep(3)
                waited = time.perf_counter() - filled_at - filled_seconds
                status, data = visitor.bootstrap()
            return {
                'distinct_addresses_each_sending_one_request': total, 'seconds_to_send_them': round(filled_seconds, 1),
                'answered': statuses.count(200), 'refused_429': statuses.count(429), 'other': total - statuses.count(200) - statuses.count(429),
                'a_new_visitor_just_after': refused, 'seconds_until_a_new_visitor_is_served_again': round(waited, 1) if status == 200 else None,
                'status_when_polling_stopped': status}
        finally:
            server.stop()

    result['page_requests_2300_addresses'] = page_requests(2300, 22)
    result['page_requests_9000_addresses'] = page_requests(9000, 24)

    server = Server().start()
    try:
        log('  request-limit tables: 75 addresses x 30 invalid user names, then a sign-in')
        resident = 'resident_' + uuid.uuid4().hex[:6]
        registered, _, _ = Client(server, source_ip=address(40, 1), keep_alive=False).register(resident)
        attackers, per_address = 75, 30
        statuses = []

        def flood(i):
            client = Client(server, source_ip=address(41, i), keep_alive=False)
            client.bootstrap()
            statuses.extend(client.request('POST', '/api/login', {'username': 'an_over_long_user_name_%04d_%012d' % (i, j), 'password': 'x'})[0]
                            for j in range(per_address))

        started = time.perf_counter()
        in_batches(range(attackers), 8, flood)
        seconds = time.perf_counter() - started
        newcomer_status, newcomer, _ = Client(server, source_ip=address(42, 1), keep_alive=False).login(resident)
        result['invalid_user_name_flood'] = {
            'addresses': attackers, 'attempts_per_address': per_address, 'attempts': attackers * per_address, 'seconds_to_send_them': round(seconds, 1),
            'resident_registered_first': registered == 200, 'attempt_statuses': {str(s): statuses.count(s) for s in sorted(set(statuses))},
            'a_registered_person_signing_in_from_a_new_address_just_after': {'status': newcomer_status, 'code': (newcomer or {}).get('status')}}
    finally:
        server.stop()

    if quick:
        result['receipt_checks_then_sign_in'] = {'skipped_in_quick_run': True}
        return result
    server = Server().start()
    try:
        log('  request-limit tables: 2,700 receipt checks (900 a minute), then a sign-in')
        resident = 'resident_' + uuid.uuid4().hex[:6]
        registered, _, _ = Client(server, source_ip=address(50, 1), keep_alive=False).register(resident)
        batches, size = 3, 900
        per_batch = []
        started = time.perf_counter()
        for batch in range(batches):
            outcomes = [None] * size

            def check(i):
                outcomes[i] = receipt_check(server, address(51, batch * size + i))

            in_batches(range(size), 8, check)
            per_batch.append({'a_receipt_check_answered_404': sum(1 for o in outcomes if o[:2] == ('receipt check', 404)),
                              'refused_429': sum(1 for o in outcomes if o[1] == 429), 'other': sum(1 for o in outcomes if o[1] not in (404, 429))})
            if batch < batches - 1:
                time.sleep(62)  # the one-minute page-request entries of this batch end; the 15-minute receipt or sign-in entries do not
        seconds = time.perf_counter() - started
        newcomer_status, newcomer, _ = Client(server, source_ip=address(52, 1), keep_alive=False).login(resident)
        result['receipt_checks_then_sign_in'] = {
            'distinct_addresses': batches * size, 'batches': per_batch, 'seconds_including_the_pauses': round(seconds, 1),
            'resident_registered_first': registered == 200,
            'a_registered_person_signing_in_from_a_new_address_just_after': {'status': newcomer_status, 'code': (newcomer or {}).get('status')}}
    finally:
        server.stop()
    return result


def phase_ceilings(quick):
    """Each ceiling gets a fresh server so earlier phases cannot colour it."""
    result = {}

    # 1. Sign-ups when every client appears to come from the same address (what a reverse proxy causes without a client header).
    server = Server().start()
    try:
        result['one_shared_address'] = attempts_until_refused(server, 45, lambda i: Client(server, keep_alive=False), 'shared')
    finally:
        server.stop()

    # 2. The same behind the trusted-proxy mode, each client sending its own X-Real-IP (the way the shipped Nginx config does).
    server = Server(proxy=True).start()
    try:
        result['trusted_proxy_with_client_address_header'] = attempts_until_refused(
            server, 45, lambda i: Client(server, real_ip='203.0.113.%d' % (10 + i), keep_alive=False), 'proxied')
    finally:
        server.stop()

    # 2b. Behind the proxy one visitor is still limited: the same address on every request is the 31st-attempt refusal again.
    server = Server(proxy=True).start()
    try:
        result['trusted_proxy_one_visitor_address'] = attempts_until_refused(
            server, 45, lambda i: Client(server, real_ip='203.0.113.200', keep_alive=False), 'onevisitor')
    finally:
        server.stop()

    # 3. A client that is not behind the proxy cannot choose its own limit bucket by sending the header.
    server = Server().start()
    try:
        result['direct_listener_ignores_client_address_header'] = attempts_until_refused(
            server, 45, lambda i: Client(server, real_ip='198.51.100.%d' % (10 + i), keep_alive=False), 'spoof')
    finally:
        server.stop()

    # 4a. A crowd of anonymous page views, more than the single limit of 1,000 sessions that 5.3.1 had. One person is signed in first.
    server = Server().start()
    try:
        target = 1100 if not quick else 600
        veteran = Client(server, source_ip=address(11, 1), keep_alive=False)
        veteran.register('veteran_%s' % uuid.uuid4().hex[:6])
        crowd = [Client(server, source_ip=address(12, i), keep_alive=False) for i in range(target)]
        outcomes, timings = [], []
        for client in crowd:  # one after another, so that "oldest" is the order in which the page views were made
            started = time.perf_counter()
            status, _ = client.bootstrap()
            timings.append(time.perf_counter() - started)
            outcomes.append(status)
        working = [client.request('POST', '/api/form-guide', {})[0] != 401 for client in crowd]  # 401 SESSION_REQUIRED: the session was dropped
        kept = [i for i, ok in enumerate(working) if ok]
        result['anonymous_crowd'] = {
            'page_views': target, 'status': {str(k): outcomes.count(k) for k in sorted(set(outcomes))},
            'sessions_still_working': len(kept), 'oldest_working_page_view': kept[0] if kept else None,
            'newest_working_page_view': kept[-1] if kept else None,
            'signed_in_person_from_before_the_crowd_still_works': veteran.request('GET', '/api/security')[0] == 200,
            'page_view_latency_first_100': summarise(timings[:100]), 'page_view_latency_last_100': summarise(timings[-100:])}
    finally:
        server.stop()

    if quick:
        result['signed_in_fill'] = result['request_limit_table'] = result['request_limit_tables'] = {'skipped_in_quick_run': True}
    else:
        # 4b. Fill the signed-in side: 1,000 sign-ups from 40 addresses (25 each; the limit is 30 per address and 15 minutes), none signs out.
        server = Server().start()
        try:
            log('  1,000 sign-ups, then the 1,001st')
            names = ['fill_%04d_%s' % (i, uuid.uuid4().hex[:5]) for i in range(1000)]
            people = [Client(server, source_ip=address(20, i % 40), keep_alive=False) for i in range(1000)]
            tally = Tally()
            cpu0 = server.cpu_seconds()
            started = time.perf_counter()

            def sign_up(i):
                status, _, seconds = people[i].register(names[i])
                tally.add(status, seconds, people[i].transport_error if status == 0 else None)

            in_batches(range(1000), 4, sign_up)
            elapsed = time.perf_counter() - started
            admitted = tally.status.get(200, 0)
            extra_status, extra, _ = Client(server, source_ip=address(21, 1), keep_alive=False).register('extra_%s' % uuid.uuid4().hex[:6])
            returning = Client(server, source_ip=address(21, 2), keep_alive=False)
            login_status, login, _ = returning.login(names[0])
            view_status, _ = Client(server, source_ip=address(21, 3), keep_alive=False).bootstrap()
            people[1].request('POST', '/api/logout', raw=b'')  # one person signs out: one slot is free
            capped_status, capped, _ = Client(server, source_ip=address(21, 4), keep_alive=False).register('capped_%s' % uuid.uuid4().hex[:6])
            back_status, _, _ = returning.login(names[0])
            result['signed_in_fill'] = {
                'sign_ups': 1000, 'seconds': round(elapsed, 1), 'status': {str(k): v for k, v in sorted(tally.status.items())}, 'admitted': admitted,
                'sign_up_latency': summarise(tally.latencies), 'server_cpu_ms_per_sign_up': round((server.cpu_seconds() - cpu0) * 1000 / 1000, 1),
                'the_1001st_sign_up': {'status': extra_status, 'code': (extra or {}).get('status')},
                'an_existing_account_signing_in': {'status': login_status, 'code': (login or {}).get('status')},
                'a_new_anonymous_page_view': view_status,
                'after_one_sign_out_a_new_sign_up': {'status': capped_status, 'code': (capped or {}).get('status')},
                'after_one_sign_out_an_existing_account_signing_in': back_status,
                'vault_file_bytes': server.vault_bytes(), 'rss_mb': server.rss_mb()}
        finally:
            server.stop()

        # 4c. The request-limit tables: crowds of distinct addresses, then a newcomer (see phase_request_limits).
        limits = phase_request_limits(False)
        result['request_limit_table'] = limits['page_requests_2300_addresses']  # the scenario of the 5.4.0 report, kept under its old name
        result['request_limit_tables'] = limits

    # 5. Idle keep-alive connections: the JDK server keeps at most 200 and closes the connection of every answer beyond that.
    for held in ([150, 250] if not quick else [250]):
        server = Server().start()
        try:
            holders = [Client(server, source_ip=address(14, i), retry_stale=False) for i in range(held)]
            in_batches(holders, 8, lambda c: c.request('GET', '/api/health'))
            newcomer = Client(server, source_ip=address(15, 1), retry_stale=False)
            statuses = [newcomer.request('GET', '/api/health')[0] for _ in range(4)]
            dropped = sum(1 for h in holders if h.request('GET', '/api/health')[0] == 0)
            result.setdefault('idle_keep_alive_connections', {})[str(held)] = {
                'idle_connections_held': held, 'later_requests_on_one_reused_connection': statuses,
                'held_connections_closed_by_the_server': dropped}
        finally:
            server.stop()

    # 6. Overload: many more simultaneous clients than the 4 workers + 64 queue slots. No client retries, so shedding is visible.
    overload = {}
    for mode, keep_alive in MODES:
        server = Server().start()
        try:
            log('  overload, 250 simultaneous clients on static assets, %s' % mode)
            overload[mode] = measured(server, closed_loop(
                250, lambda i: Client(server, source_ip=address(16, i), keep_alive=keep_alive, retry_stale=False, timeout=3),
                lambda client, i: client.request('GET', '/app.js')[::2]), 3 if quick else 6)
        finally:
            server.stop()
    result['overload_250_clients'] = overload
    return result


# ------------------------------------------------------------------------------------------------------------ the report
def environment(jar):
    model = None
    try:
        with open('/proc/cpuinfo') as handle:
            model = next((line.split(':', 1)[1].strip() for line in handle if line.startswith('model name')), None)
    except OSError:
        pass
    memory = None
    try:
        with open('/proc/meminfo') as handle:
            memory = round(int(handle.readline().split()[1]) / 1024)
    except OSError:
        pass
    java = subprocess.run(['java', '-version'], capture_output=True, text=True, env=dict(os.environ, JAVA_TOOL_OPTIONS=''))
    return {'cpu_count': os.cpu_count(), 'cpu_model': model, 'memory_mb': memory, 'python': platform.python_version(),
            'java': next((line for line in (java.stderr or java.stdout).splitlines() if not line.startswith('Picked up ')), None),  # the JVM's own notice about JAVA_TOOL_OPTIONS is not the version
            'java_options': JAVA_OPTIONS or 'default heap',
            'kernel': platform.release(), 'jar': jar.name, 'jar_sha256': hashlib.sha256(jar.read_bytes()).hexdigest(),
            'load_generator_shares_the_machine': True, 'tls': False, 'network': 'loopback', 'storage_profile': 'local files, one JVM'}


def main():
    global JAVA_OPTIONS
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / 'build' / 'capacity_probe_results.json')
    parser.add_argument('--seconds', type=float, default=8.0, help='length of each measured step')
    parser.add_argument('--users', type=int, default=120, help='registered customers for the authenticated steps (8 to 250)')
    parser.add_argument('--heap-mb', type=int, default=0, help='start the JVM with -Xmx<N>m (the cloud service unit uses 256)')
    parser.add_argument('--only', choices=['load', 'growth', 'ceilings', 'request_limits'], help='run one group; its results are merged into an existing --output of the same build')
    parser.add_argument('--quick', action='store_true', help='short smoke run: 2 s steps, 24 users, fewer ceilings')
    args = parser.parse_args()
    if args.quick:
        args.seconds, args.users = 2.0, 24
    if not 8 <= args.users <= 250:
        parser.error('--users must be between 8 and 250 (the server holds at most 1,000 signed-in sessions)')
    if args.heap_mb:
        JAVA_OPTIONS = '-Xmx%dm' % args.heap_mb
    named = re.search(r"build/(tax-platform-startup-[0-9.]+\.jar)", (ROOT / 'run.py').read_text(encoding='utf-8'))
    jars = [ROOT / 'build' / named.group(1)] if named and (ROOT / 'build' / named.group(1)).is_file() else []
    if not jars:
        raise SystemExit('The JAR that run.py launches is missing; run build.py first.')
    if not source_addresses_work():
        raise SystemExit('This machine does not let a client bind 127.0.x.y source addresses; the probe needs them to simulate users.')
    version = jars[0].name[len('tax-platform-startup-'):-len('.jar')]
    report = None
    if args.only and args.output.is_file():
        previous = json.loads(args.output.read_text(encoding='utf-8'))
        if previous.get('application_version') == version and previous.get('environment', {}).get('java_options') == (JAVA_OPTIONS or 'default heap'):
            report = previous
    if report is None:
        report = {'schema': 'taxdesk-capacity-probe-1', 'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  'application_version': version, 'environment': environment(jars[0]),
                  'model': {'user_levels': [], 'per_user_requests_per_second': 2.0, 'seconds_per_step': args.seconds,
                            'note': 'Simulated users each have their own address and session; every API request counts against the 180/minute per-session limit.',
                            'connection_patterns': {
                                'connection_per_request': 'A new connection for every request, closed by the client afterwards. This is what the shipped Nginx configuration does (no upstream pool).',
                                'keep_alive': 'One connection per user kept open between requests: a browser talking to the server directly, or a proxy with an upstream keep-alive pool.'},
                            'stale_connection_retries': 'A reused connection that the server closed while idle is retried once on a fresh connection, as browsers do; the retries are counted per step.'},
                  'claims': {'capacity_for_100000_users': False, 'production_capacity': False, 'security_test': False, 'tax_approval': False}}

    def save():  # after every phase, so an interrupted run keeps what it measured
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + '.part')
        temporary.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        os.replace(temporary, args.output)

    if args.only in (None, 'load'):
        server = Server().start()
        try:
            log('catalog and sessions')
            probe = Client(server, keep_alive=False)
            catalog = probe.request('GET', '/api/form-guide')[1]
            levels = [25, 100, 250] if not args.quick else [8, 16]
            clients = [Client(server, source_ip=address(9, i), keep_alive=False) for i in range(max(levels))]
            in_batches(clients, 8, lambda c: c.bootstrap())
            sessions = clients
            report['model']['user_levels'] = levels
            report['model']['seconds_per_step'] = args.seconds
            report['idle'] = {'server_rss_mb': server.rss_mb(), 'server_threads': server.threads()}
            log('warm-up (not measured)')
            warm = closed_loop(8, lambda i: Client(server, source_ip=address(20, i), keep_alive=False), lambda client, i: client.request('GET', '/app.js')[::2])
            warm(time.perf_counter() + 3, Tally())
            rng = random.Random(1)
            paced(sessions[:8], 4.0, lambda client, i: client.request('POST', '/api/form-guide', {'facts': random_facts(catalog, rng)})[::2])(time.perf_counter() + 3, Tally())
            log('static assets')
            report['static_assets'] = phase_static(server, args.seconds, [1, 4, 16, 64] if not args.quick else [1, 8])
            save()
            log('public form guide')
            report['public_form_guide'] = phase_public_guide(server, args.seconds, levels, 2.0, catalog, sessions)
            save()
            log('accounts and password hashing')
            names, customers, registered = phase_accounts(server, args.users)
            report['registration'] = registered
            report['login'] = phase_logins(server, names, [1, 2, 4] if not args.quick else [1, 2])
            save()
            report['authenticated_case_writes'] = phase_case_writes(
                server, customers, args.seconds, [n for n in (8, 32, 120, 250) if n <= len(names)] if not args.quick else [8], catalog)
            report['after_load'] = {'server_rss_mb': server.rss_mb(), 'server_threads': server.threads(), 'accounts': len(names)}
            save()
            for client in clients + customers:
                client.close()
        finally:
            server.stop()
    if args.only in (None, 'growth'):
        log('store growth')
        report['store_growth'] = phase_growth(args.seconds, args.quick)
        save()
    if args.only in (None, 'ceilings'):
        log('ceilings')
        report['ceilings'] = phase_ceilings(args.quick)
        save()
    if args.only == 'request_limits':
        log('request-limit tables')
        report['request_limit_tables'] = phase_request_limits(args.quick)
        save()
    log('wrote ' + str(args.output))
    print(json.dumps({'output': str(args.output), 'application_version': report['application_version']}))


if __name__ == '__main__':
    main()
