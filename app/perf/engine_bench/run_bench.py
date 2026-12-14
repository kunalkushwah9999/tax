"""ADR-013 micro-benchmark driver. Usage: python3 -I app/perf/engine_bench/run_bench.py --date YYYY-MM-DD [--out FILE]
Builds the Java sources, checks Python/Java parity on vectors.tsv, then times the stand-in pack in-process (Java)
versus a JVM-supervised Python worker pool, 30 closed-loop threads (zero think time = worst case).
Output is labelled NOT_REPRESENTATIVE: whatever machine this runs on is not the target VM."""
import json, os, platform, statistics, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(os.path.dirname(HERE))
CLS = "com.taxplatform.app.bench.EngineBench"


def sh(args, timeout=280):
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def main():
    date = sys.argv[sys.argv.index("--date") + 1] if "--date" in sys.argv else time.strftime("%Y-%m-%d", time.gmtime())
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(APP, "perf", "ENGINE_BENCH_%s.json" % date)
    cls_dir = tempfile.mkdtemp(prefix="bench_cls_")
    rc, so, se = sh(["java", os.path.join(APP, "tools", "JavaBuild.java"), cls_dir, os.path.join(APP, "src", "main", "java")])
    if rc != 0:
        print("BUILD FAILED", so, se); sys.exit(1)
    rc, so, _ = sh(["java", "-cp", cls_dir, CLS, "vectors", os.path.join(HERE, "vectors.tsv")])
    if rc != 0:
        print("PARITY FAILED", so); sys.exit(1)
    worker = os.path.join(HERE, "worker.py")
    cpu = ""
    try:
        cpu = [l for l in open("/proc/cpuinfo") if l.startswith("model name")][0].split(":", 1)[1].strip()
    except Exception:
        pass
    _, _, jv = sh(["java", "-version"])
    rc, so, _ = sh(["java", "-cp", cls_dir, CLS, "pbkdf2", "600000", "7"])
    pbkdf2 = json.loads(so)
    grid = []
    for repeat, label in ((1, "light"), (200, "medium"), (2000, "heavy")):
        calls_inproc = {1: 2000, 200: 200, 2000: 30}[repeat]
        calls_side = {1: 100, 200: 30, 2000: 10}[repeat]
        grid.append(("inproc", 0, repeat, label, calls_inproc))
        for w in (1, 2):
            grid.append(("sidecar", w, repeat, label, calls_side))
        if repeat > 1:   # fair FIFO admission control (permits/workers = 1 and 2) for the CPU-bound weights
            grid.append(("inproc-gated", 1, repeat, label, calls_inproc))
            for w in (1, 2):
                grid.append(("sidecar-fair", w, repeat, label, calls_side))
    runs = []
    for mode, w, repeat, label, calls in grid:
        reps = []
        for _ in range(3):
            rc, so, se = sh(["java", "-cp", cls_dir, CLS, "run", mode, str(w), "30", str(calls), str(repeat), worker])
            if rc != 0:
                print("RUN FAILED", mode, w, repeat, se[:300]); sys.exit(1)
            reps.append(json.loads(so))
        med = lambda k: round(statistics.median(r[k] for r in reps), 3)
        runs.append({"hosting": mode, "workers_or_permits": w, "weight": label, "repeat": repeat, "threads": 30,
                     "calls_per_run": reps[0]["calls"], "errors": sum(r["errors"] for r in reps),
                     "median_of_3": {"p50_ms": med("p50_ms"), "p95_ms": med("p95_ms"), "p99_ms": med("p99_ms"),
                                     "mean_ms": med("mean_ms"), "throughput_rps": med("throughput_rps")},
                     "raw_p95_ms": [r["p95_ms"] for r in reps]})
        print(mode, w, label, runs[-1]["median_of_3"])
    doc = {"schema": "taxdesk.perf.engine_bench/1", "representative": False, "label": "NOT_REPRESENTATIVE", "date": date,
           "purpose": "ADR-013 engine hosting decision input; NOT a capacity claim",
           "workload": "BENCH_REF stand-in pack, invented parameters (BENCH_ONLY_NOT_LAW); weight = inner repeat count",
           "method": "30 closed-loop client threads, zero think time, JVM -> in-process port OR JVM-supervised python3 -I worker pool over framed stdin/stdout pipes; latency measured by the caller incl. queue wait; median of 3 runs",
           "machine": {"cpu_model": cpu, "logical_cpus": os.cpu_count(), "arch": platform.machine(), "python": platform.python_version(),
                       "jdk": jv.strip().splitlines()[0] if jv else "", "target_vm": "NOT this machine (Ampere A1, 2 OCPU / 12 GB is the target)"},
           "pbkdf2_sample": pbkdf2, "runs": runs}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    print("WROTE", out)


if __name__ == "__main__":
    main()
