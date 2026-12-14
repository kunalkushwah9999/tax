# ADR-013: how the rule packs are hosted behind the API

Status: DRAFT_UNAPPROVED (proposed by DEV-06, not reviewed by the lead). Decision input: `app/perf/ENGINE_BENCH_2026-12-11.json`, labelled NOT_REPRESENTATIVE.

## Context

The rule packs are Python `Decimal` reference implementations with hand-derived vectors and mutation checks; CA reviewers read that Python. `/api/v1/compute` must answer
inside a p95 of 300 ms (TARGET, not a claim) on one 2-OCPU Ampere VM that also runs MySQL and Nginx. Tax law changes every year, so whatever hosts the packs is edited often.
The platform is a JDK-only JVM. Pipeline order (ADR-012): head packs, SETOFF, DEDVIA, LIABILITY.

## Options

**(a) Port every pack to Java, with shared vector files.**
- Advantages: one runtime and one process; no IPC failure modes; lowest latency (in-process p50 0.002 ms against 0.024 ms through the sidecar); about 8x (medium) to 6.6x (heavy) less CPU per call for Decimal-heavy arithmetic in the sandbox.
- Disadvantages: two implementations of every rule in a product whose whole value is a correct number; a yearly budget change means two edits and two reviews; nine developers deliver Python, so ports lag; `BigDecimal` and `Decimal` differ in small, dangerous ways (division scale, context precision, rounding-mode names); CA reviewers cannot read the Java as easily as the reference.
- Fix: shared vector files run against both languages (done for the stand-in pack: 26 vectors, Python and Java agree, T-BEN-43); a nightly differential fuzz between the two; port only packs that are stable and measured hot (this is option c).

**(b) Python sidecar: a JVM-supervised pool of worker processes, packs unchanged.**
- Advantages: the code that production runs is the code that was reviewed; no porting; a rule change is a pack drop, not a Java release; a worker crash or hang cannot take the JVM down; a runaway call is killed by the supervisor.
- Disadvantages: a second runtime on the VM (about 0.2 GiB); process supervision (spawn, ping, restart, kill) is code that must be right; IPC adds about 22 microseconds per call (negligible); Python spends about 8x to 6.6x the CPU of the Java port on the same arithmetic, so a heavy pack eats more of the closed-loop budget; the worker runs rule code on untrusted data.
- Fix: the JVM owns the lifecycle; per-call deadline `compute.deadline_ms` kills and respawns the worker (504 `ENGINE_TIMEOUT`); a fair FIFO admission gate sized to the cores (see the benchmark); every answer is checked against the envelope contract and anything else is 502 `ENGINE_CONTRACT_VIOLATION`; workers run `python3 -I`, as an unprivileged user, with `RLIMIT_AS` 512 MiB, recycled after 10,000 calls; input is data only, never evaluated; frames are capped at 1 MB.
  Transport is stdin/stdout pipes of JVM-owned children, not a TCP port: nothing listens, the JVM owns the lifecycle, and the overhead is lower. Localhost HTTP was NOT_MEASURED.

**(c) Hybrid: sidecar by default, a Java port only for packs that are measured hot and stable.**
- Advantages: spends porting effort only where a number justifies it; keeps (b)'s single reviewed source for the long tail.
- Disadvantages: two code paths and per-pack routing; a promoted pack has the drift problem of (a).
- Fix: promotion needs a vector file with at least 12 hand-derived vectors, a differential fuzz run, and a shadow mode in which both answers are computed and compared before the Java answer is served; the route is a per-pack config flag with automatic fallback to Python on any divergence.

## Benchmark (what was measured, and what it can and cannot say)

Method: 30 closed-loop caller threads with zero think time (the worst case), a stand-in pack with invented parameters (BENCH_ONLY_NOT_LAW) at three weights (light about 0.01 ms of Python, medium about 1 ms, heavy about 7 ms),
Java in-process against the JVM-supervised Python pool, median of 3 runs, latency measured by the caller including queue wait. Machine: Intel(R) Xeon(R) Processor @ 2.30GHz, 1 logical CPU, JDK 21.0.13.1 2026-11-17, Python 3.12.
NOT_REPRESENTATIVE: not the target VM (Ampere A1, 2 OCPU), one CPU, no MySQL, Nginx or TLS running, JDK 21 not 17, synthetic pack. `workers_or_permits` equal to the CPU count (1) is the matched configuration; 2 on one CPU is oversubscribed. Milliseconds.

| hosting | workers or permits | weight | p50 | p95 | p99 | calls/s |
|---|---|---|---|---|---|---|
| inproc | 0 | light | 0.002 | 0.003 | 0.006 | 358604 |
| sidecar | 1 | light | 0.024 | 7.3 | 26.8 | 19799 |
| sidecar | 2 | light | 0.050 | 1.6 | 37.7 | 19794 |
| inproc | 0 | medium | 0.096 | 0.198 | 77.6 | 9232 |
| sidecar | 1 | medium | 0.998 | 127.6 | 187.1 | 1067 |
| sidecar | 2 | medium | 2.0 | 175.7 | 315.0 | 1025 |
| inproc-gated | 1 | medium | 3.4 | 5.2 | 8.9 | 8125 |
| sidecar-fair | 1 | medium | 28.7 | 33.3 | 36.5 | 1019 |
| sidecar-fair | 2 | medium | 27.9 | 32.1 | 33.4 | 1057 |
| inproc | 0 | heavy | 1.3 | 177.4 | 344.1 | 876 |
| sidecar | 1 | heavy | 8.1 | 769.9 | 1167.4 | 142 |
| sidecar | 2 | heavy | 16.0 | 871.0 | 1375.1 | 139 |
| inproc-gated | 1 | heavy | 31.4 | 35.8 | 38.2 | 934 |
| sidecar-fair | 1 | heavy | 210.4 | 227.8 | 238.3 | 141 |
| sidecar-fair | 2 | heavy | 200.4 | 219.1 | 224.1 | 146 |

What the data supports:
1. Hosting overhead is not the problem. A light call costs 0.002 ms in-process and 0.024 ms through the pipe pool.
2. The tail is decided by admission, not by language. With 30 callers fighting for one CPU and no gate, the sidecar's p95 was 127.6 ms (medium) and 769.9 ms (heavy), and even the in-process heavy run reached 177.4 ms. A fair FIFO gate with permits equal to the CPUs brought them to 33.3, 227.8 and 35.8 ms. Little's law holds in the data: mean latency times throughput is about 30 (T-BEN-52, T-BEN-53).
3. Python costs more CPU per call: medium 0.98 ms against 0.12 ms, heavy 7.1 ms against 1.07 ms of service time. Against the budget of 16.7 ms per request (CAPACITY_MODEL section 2) a Python pack of about 7 ms is acceptable; a pack ten times heavier would not survive a zero-think-time load test, although it would be fine for real users (compute arrives at about 1.7 per second at peak).

It does not say anything about the Ampere VM, about MySQL contention, or about real packs. DEV-09's tool on the VM is the real test.

## Decision

Option (b) for milestone 1, behind an `EngineAdapter` interface, with option (c) as a measured escalation path.

```java
public interface EngineAdapter {
    EngineResult compute(EngineRequest request, long deadlineMs) throws EngineException;   // pure; never throws on bad data, returns SCOPE_BLOCKED or an error code
}
// EngineRequest(requestId, iciCanonicalJson, includeWorkings); EngineResult(status, envelopes, packManifest, durationMs)
// EngineException codes map 1:1 to ENGINE_UNAVAILABLE 503, OVERLOADED 503, ENGINE_TIMEOUT 504, ENGINE_CONTRACT_VIOLATION 502
```

- The whole pipeline (head packs, SETOFF, DEDVIA, LIABILITY) runs inside the sidecar as one call, so one request is one round trip and the ADR-012 order lives in one reviewed place. The orchestrator's owner is the lead: NEEDS_VERIFICATION.
- Admission is a fair FIFO gate, permits equal to `engine.workers` (2), at most `compute.queue_max` (16) waiters, at most `compute.queue_wait_ms` (1000 ms), then 503 `OVERLOADED`. Never rely on the OS scheduler to share the CPU among 30 compute threads.
- The pack manifest (ids, versions, file hashes) is loaded at start-up, pinned, and stored with every run.
- Promotion trigger for (c): a pack whose p95 service time on the target VM is above 10 ms (`design_service_ms`), or any closed-loop run that misses 300 ms with a service time above 16.7 ms. Promotion needs the vector, fuzz and shadow-mode conditions above.

## Consequences and open items

- S2 builds the adapter with a stub engine and the supervisor; S3 attacks it (hostile frames, oversized frames, worker kill during a call); S4 runs the sandbox smoke load; DEV-09 measures on the VM.
- Circuit breaker (S2): after 3 timeouts for the same input hash within 60 s, answer ENGINE_TIMEOUT immediately for that hash for 5 minutes, so one poisoned input cannot keep killing workers.
- The Python pack code is the single source of truth; the Java fast path, if ever built, is a cache of it, not a second opinion.
