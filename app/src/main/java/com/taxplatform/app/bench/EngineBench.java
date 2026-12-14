package com.taxplatform.app.bench;

import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Semaphore;
import java.util.concurrent.atomic.AtomicInteger;

/** ADR-013 micro-benchmark harness. Modes: vectors | pbkdf2 | run. Results are NOT_REPRESENTATIVE of the target VM. */
public final class EngineBench {
    interface Backend { void call(int i) throws Exception; void close(); }

    public static void main(String[] a) throws Exception {
        switch (a[0]) {
            case "vectors" -> vectors(Path.of(a[1]));
            case "pbkdf2" -> pbkdf2(Integer.parseInt(a[1]), Integer.parseInt(a[2]));
            case "run" -> run(a[1], Integer.parseInt(a[2]), Integer.parseInt(a[3]), Integer.parseInt(a[4]),
                    Integer.parseInt(a[5]), a.length > 6 ? a[6] : "");
            default -> { System.err.println("unknown mode " + a[0]); System.exit(2); }
        }
    }

    static void vectors(Path tsv) throws Exception {
        int ok = 0, bad = 0;
        for (String ln : Files.readAllLines(tsv, StandardCharsets.UTF_8)) {
            if (ln.isBlank() || ln.startsWith("#")) continue;
            String[] f = ln.split("\t", -1);
            String got, exp;
            try {
                RefPack.Result r = RefPack.compute(f[1], f[2], f[3], 1);
                got = String.join("|", r.taxable().toPlainString(), r.tax().toPlainString(), r.cess().toPlainString(), r.total().toPlainString());
                exp = String.join("|", f[4], f[5], f[6], f[7]);
            } catch (RefPack.PackException e) {
                got = "ERR|" + e.code;
                exp = f[4] + "|" + f[5];
            }
            if (got.equals(exp)) { ok++; System.out.println("VEC " + f[0] + " PASS"); }
            else { bad++; System.out.println("VEC " + f[0] + " FAIL got=" + got + " exp=" + exp); }
        }
        System.out.println("VECRESULT ok=" + ok + " bad=" + bad);
        System.exit(bad == 0 ? 0 : 1);
    }

    static void pbkdf2(int iterations, int reps) throws Exception {
        SecretKeyFactory f = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256");
        byte[] salt = new byte[16];
        Arrays.fill(salt, (byte) 7);
        char[] pw = "bench-only-synthetic-password".toCharArray();
        f.generateSecret(new PBEKeySpec(pw, salt, iterations, 256));          // warm-up, discarded
        double[] ms = new double[reps];
        for (int i = 0; i < reps; i++) {
            long t0 = System.nanoTime();
            f.generateSecret(new PBEKeySpec(pw, salt, iterations, 256));
            ms[i] = (System.nanoTime() - t0) / 1e6;
        }
        Arrays.sort(ms);
        System.out.println(String.format(Locale.ROOT,
                "{\"mode\":\"pbkdf2\",\"algorithm\":\"PBKDF2WithHmacSHA256\",\"iterations\":%d,\"reps\":%d,\"median_ms\":%.1f,\"min_ms\":%.1f,\"max_ms\":%.1f}",
                iterations, reps, ms[reps / 2], ms[0], ms[reps - 1]));
    }

    static String request(int i, int repeat) {
        long salary = 100000L + (i % 977) * 1000L;
        return "{\"regime\":\"" + (i % 2 == 0 ? "NEW" : "OLD") + "\",\"salary\":\"" + salary + ".00\",\"interest\":\"0.00\",\"repeat\":" + repeat + "}";
    }

    /** In-process port; permits > 0 puts a FAIR FIFO semaphore (admission control sized to cores) in front of the compute. */
    static final class InProc implements Backend {
        final int repeat;
        final Semaphore gate;
        InProc(int repeat, int permits) { this.repeat = repeat; this.gate = permits > 0 ? new Semaphore(permits, true) : null; }
        public void call(int i) throws Exception {
            long salary = 100000L + (i % 977) * 1000L;
            if (gate != null) gate.acquire();
            try {
                RefPack.compute(i % 2 == 0 ? "NEW" : "OLD", salary + ".00", "0.00", repeat);
            } finally {
                if (gate != null) gate.release();
            }
        }
        public void close() {}
    }

    /** JVM-supervised pool of Python worker processes, framed JSON over stdin/stdout pipes (no listening socket). */
    static final class Sidecar implements Backend {
        static final class W { Process p; OutputStream out; InputStream in; }
        final BlockingQueue<W> idle;
        final List<W> all = new ArrayList<>();
        final int repeat;

        Sidecar(int workers, String workerPy, int repeat, boolean fair) throws Exception {
            this.repeat = repeat;
            idle = new ArrayBlockingQueue<>(workers, fair);
            for (int k = 0; k < workers; k++) {
                W w = new W();
                w.p = new ProcessBuilder("python3", "-I", workerPy).redirectError(ProcessBuilder.Redirect.DISCARD).start();
                w.out = new BufferedOutputStream(w.p.getOutputStream(), 8192);
                w.in = new BufferedInputStream(w.p.getInputStream(), 8192);
                all.add(w);
                idle.put(w);
            }
        }

        public void call(int i) throws Exception {
            byte[] req = request(i, repeat).getBytes(StandardCharsets.UTF_8);
            W w = idle.take();
            try {
                w.out.write(ByteBuffer.allocate(4).putInt(req.length).array());
                w.out.write(req);
                w.out.flush();
                byte[] hdr = w.in.readNBytes(4);
                if (hdr.length < 4) throw new java.io.IOException("worker closed");
                int n = ByteBuffer.wrap(hdr).getInt();
                byte[] body = w.in.readNBytes(n);
                if (body.length < n || body.length < 12 || body[2] != 'p') throw new java.io.IOException("bad frame");
            } finally {
                idle.put(w);
            }
        }

        public void close() { for (W w : all) w.p.destroyForcibly(); }
    }

    static void run(String mode, int workers, int threads, int calls, int repeat, String workerPy) throws Exception {
        Backend be = switch (mode) {
            case "inproc" -> new InProc(repeat, 0);
            case "inproc-gated" -> new InProc(repeat, workers);
            case "sidecar" -> new Sidecar(workers, workerPy, repeat, false);
            case "sidecar-fair" -> new Sidecar(workers, workerPy, repeat, true);
            default -> throw new IllegalArgumentException("mode " + mode);
        };
        int warm = mode.startsWith("inproc") ? 3000 : 30 * workers;
        for (int i = 0; i < warm; i++) be.call(i);
        long[][] lat = new long[threads][calls];
        AtomicInteger errors = new AtomicInteger();
        ExecutorService ex = Executors.newFixedThreadPool(threads);
        CountDownLatch start = new CountDownLatch(1), done = new CountDownLatch(threads);
        for (int t = 0; t < threads; t++) {
            final int ti = t;
            ex.submit(() -> {
                try {
                    start.await();
                    for (int c = 0; c < calls; c++) {
                        long t0 = System.nanoTime();
                        try { be.call(ti * calls + c); } catch (Exception e) { errors.incrementAndGet(); }
                        lat[ti][c] = System.nanoTime() - t0;
                    }
                } catch (InterruptedException ignored) {
                    Thread.currentThread().interrupt();
                } finally {
                    done.countDown();
                }
            });
        }
        long w0 = System.nanoTime();
        start.countDown();
        done.await();
        long wallNs = System.nanoTime() - w0;
        ex.shutdown();
        be.close();
        long[] all = new long[threads * calls];
        for (int t = 0; t < threads; t++) System.arraycopy(lat[t], 0, all, t * calls, calls);
        Arrays.sort(all);
        int n = all.length;
        double sum = 0;
        for (long v : all) sum += v;
        System.out.println(String.format(Locale.ROOT,
                "{\"mode\":\"%s\",\"workers\":%d,\"threads\":%d,\"calls_per_thread\":%d,\"repeat\":%d,\"calls\":%d,\"errors\":%d,"
                        + "\"p50_ms\":%.3f,\"p95_ms\":%.3f,\"p99_ms\":%.3f,\"max_ms\":%.3f,\"mean_ms\":%.3f,\"throughput_rps\":%.1f,\"wall_s\":%.2f}",
                mode, workers, threads, calls, repeat, n, errors.get(),
                pct(all, 50), pct(all, 95), pct(all, 99), all[n - 1] / 1e6, sum / n / 1e6, n / (wallNs / 1e9), wallNs / 1e9));
    }

    static double pct(long[] sorted, double p) {
        int idx = (int) Math.ceil(p / 100.0 * sorted.length) - 1;
        return sorted[Math.max(0, Math.min(sorted.length - 1, idx))] / 1e6;
    }
}
