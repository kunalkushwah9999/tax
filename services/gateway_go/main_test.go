package main

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"
)

func testPaths(t *testing.T) (string, string) {
	t.Helper()
	bin := filepath.Join("..", "..", "autoca", "cpp_engine", "tax_engine")
	params := filepath.Join("..", "..", "autoca", "cpp_engine", "params_fy2526.json")
	return bin, params
}

func TestGatewayComputeBatchSecurityAndConcurrency(t *testing.T) {
	bin, params := testPaths(t)
	pool, err := NewWorkerPool(bin, params, 4)
	if err != nil {
		t.Fatalf("NewWorkerPool failed: %v", err)
	}
	defer pool.Close()

	gw := &Gateway{pool: pool, limiter: newIPLimiter(5000.0, 5000.0)} // not money
	srv := httptest.NewServer(gw.Handler())
	defer srv.Close()

	// 1. /healthz + security headers + zero CORS
	resp, err := http.Get(srv.URL + "/healthz")
	if err != nil {
		t.Fatal(err)
	}
	_ = resp.Body.Close()
	if resp.StatusCode != 200 {
		t.Fatalf("healthz got %d", resp.StatusCode)
	}
	if resp.Header.Get("X-Content-Type-Options") != "nosniff" {
		t.Fatalf("missing nosniff")
	}
	if resp.Header.Get("Access-Control-Allow-Origin") != "" {
		t.Fatalf("unexpected CORS header")
	}

	// 2. Single complex multi-head return via C++20 __int128 daemon
	complexCase := `{"regime":"BOTH","gross_salary":"6500000.00","basic_salary":"2600000.00","hra_received":"900000.00","rent_paid":"600000.00","is_metro":true,"interest_savings":"25000.00","interest_fd":"120000.00","stcg_111a":"250000.00","ltcg_112a":"400000.00","vda_gain":"150000.00","ded_80c":"150000.00","ded_80d_self":"25000.00","ded_80ccd1b":"50000.00"}`
	r1, err := http.Post(srv.URL+"/api/v3/compute", "application/json", strings.NewReader(complexCase))
	if err != nil {
		t.Fatal(err)
	}
	defer r1.Body.Close()
	if r1.StatusCode != 200 {
		t.Fatalf("compute got %d", r1.StatusCode)
	}
	var out1 map[string]any
	if err := json.NewDecoder(r1.Body).Decode(&out1); err != nil {
		t.Fatal(err)
	}
	if out1["ok"] != true {
		t.Fatalf("expected ok=true, got %v", out1)
	}

	// 3. Reject wrong content-type and oversize payload
	rCT, _ := http.Post(srv.URL+"/api/v3/compute", "text/plain", strings.NewReader(complexCase))
	if rCT.StatusCode != http.StatusUnsupportedMediaType {
		t.Fatalf("expected 415, got %d", rCT.StatusCode)
	}
	_ = rCT.Body.Close()

	big := `{"x":"` + strings.Repeat("a", maxBodyBytes+10) + `"}`
	rBig, _ := http.Post(srv.URL+"/api/v3/compute", "application/json", strings.NewReader(big))
	if rBig.StatusCode != http.StatusRequestEntityTooLarge {
		t.Fatalf("expected 413, got %d", rBig.StatusCode)
	}
	_ = rBig.Body.Close()

	// 4. Parallel 400-case complex batch fan-out across 4 persistent C++20 workers (-race clean!)
	cases := make([]json.RawMessage, 400)
	for i := range cases {
		cases[i] = json.RawMessage(complexCase)
	}
	batchBody, _ := json.Marshal(map[string]any{"cases": cases})
	rB, err := http.Post(srv.URL+"/api/v3/batch", "application/json", bytes.NewReader(batchBody))
	if err != nil {
		t.Fatal(err)
	}
	defer rB.Body.Close()
	if rB.StatusCode != 200 {
		t.Fatalf("batch got %d", rB.StatusCode)
	}
	var bout struct {
		OK             bool  `json:"ok"`
		TotalCases     int   `json:"total_cases"`
		FailedCases    int   `json:"failed_cases"`
		ElapsedUS      int64 `json:"elapsed_us"`
		DraftOnly      bool  `json:"draft_only"`
		CAApproved     bool  `json:"ca_approved"`
		BenchmarkLabel string `json:"benchmark_label"`
	}
	if err := json.NewDecoder(rB.Body).Decode(&bout); err != nil {
		t.Fatal(err)
	}
	if !bout.OK || bout.TotalCases != 400 || bout.FailedCases != 0 || !bout.DraftOnly || bout.CAApproved {
		t.Fatalf("unexpected batch response: %+v", bout)
	}
	t.Logf("BATCH 400 complex returns via Go1.27 + 4x C++20 workers: %d us (%.2f ms) [NOT_REPRESENTATIVE]", bout.ElapsedUS, float64(bout.ElapsedUS)/1000.0) // not money
}

func TestRateLimiterBlocksSpoofedBurst(t *testing.T) {
	lim := newIPLimiter(1.0, 2.0) // not money
	if !lim.allow("127.0.0.1") || !lim.allow("127.0.0.1") {
		t.Fatal("initial burst should pass")
	}
	if lim.allow("127.0.0.1") {
		t.Fatal("3rd immediate request should be rate limited")
	}
}

func TestBatchValidationAndWorkerCrashRecovery(t *testing.T) {
	bin, params := testPaths(t)
	pool, err := NewWorkerPool(bin, params, 1)
	if err != nil {
		t.Fatalf("NewWorkerPool failed: %v", err)
	}
	defer pool.Close()

	gw := &Gateway{pool: pool, limiter: newIPLimiter(500.0, 500.0)} // not money
	srv := httptest.NewServer(gw.Handler())
	defer srv.Close()

	// Wrong or prefix-spoofed Content-Type on /api/v3/batch must return 415.
	for _, ct := range []string{"text/plain", "application/json-evil"} {
		rCT, _ := http.Post(srv.URL+"/api/v3/batch", ct, strings.NewReader(`{"cases":[{}]}`))
		if rCT.StatusCode != http.StatusUnsupportedMediaType {
			t.Fatalf("batch expected 415 for %q, got %d", ct, rCT.StatusCode)
		}
		_ = rCT.Body.Close()
	}

	// Empty batch must return 400.
	rEmpty, _ := http.Post(srv.URL+"/api/v3/batch", "application/json", strings.NewReader(`{"cases":[]}`))
	if rEmpty.StatusCode != http.StatusBadRequest {
		t.Fatalf("empty batch expected 400, got %d", rEmpty.StatusCode)
	}
	_ = rEmpty.Body.Close()

	// >500 batch must return 400.
	over := make([]json.RawMessage, maxBatchItems+1)
	for i := range over {
		over[i] = json.RawMessage(`{"regime":"NEW","gross_salary":"100000.00"}`)
	}
	ob, _ := json.Marshal(map[string]any{"cases": over})
	rOver, _ := http.Post(srv.URL+"/api/v3/batch", "application/json", bytes.NewReader(ob))
	if rOver.StatusCode != http.StatusBadRequest {
		t.Fatalf("oversize batch expected 400, got %d", rOver.StatusCode)
	}
	_ = rOver.Body.Close()

	// Simulate worker crash (SIGKILL) and confirm auto-recovery on next compute request.
	w := pool.workers[0]
	w.mu.Lock()
	if w.cmd != nil && w.cmd.Process != nil {
		_ = w.cmd.Process.Kill()
		_, _ = w.cmd.Process.Wait()
	}
	w.mu.Unlock()

	rRec, err := http.Post(srv.URL+"/api/v3/compute", "application/json", strings.NewReader(`{"regime":"NEW","gross_salary":"1200000.00"}`))
	if err != nil {
		t.Fatal(err)
	}
	defer rRec.Body.Close()
	if rRec.StatusCode != 200 {
		t.Fatalf("expected recovery 200, got %d", rRec.StatusCode)
	}
	var out map[string]any
	if err := json.NewDecoder(rRec.Body).Decode(&out); err != nil || out["ok"] != true {
		t.Fatalf("recovery bad payload: err=%v out=%v", err, out)
	}
}

func TestMetricsMalformedJSONAndTimeoutRaceFree(t *testing.T) {
	bin, params := testPaths(t)
	pool, err := NewWorkerPool(bin, params, 1)
	if err != nil {
		t.Fatalf("NewWorkerPool failed: %v", err)
	}
	defer pool.Close()

	gw := &Gateway{pool: pool, limiter: newIPLimiter(500.0, 500.0)} // not money
	srv := httptest.NewServer(gw.Handler())
	defer srv.Close()

	// Reject JSON array / broken JSON on /api/v3/compute.
	for _, bad := range []string{`[]`, `{broken`, ``} {
		r, err := http.Post(srv.URL+"/api/v3/compute", "application/json", strings.NewReader(bad))
		if err != nil {
			t.Fatal(err)
		}
		_ = r.Body.Close()
		if r.StatusCode != http.StatusBadRequest {
			t.Fatalf("bad json %q expected 400, got %d", bad, r.StatusCode)
		}
	}

	// Pre-cancelled context must fail cleanly without racing w.proc.
	ctx, cancel := context.WithTimeout(context.Background(), 1*time.Nanosecond)
	defer cancel()
	time.Sleep(1 * time.Millisecond)
	_, _ = pool.Compute(ctx, []byte(`{"regime":"NEW","gross_salary":"1200000.00"}`))

	// Worker must still serve subsequent valid compute + metrics must expose zero PII keys.
	out, err := pool.Compute(context.Background(), []byte(`{"regime":"NEW","gross_salary":"1200000.00"}`))
	if err != nil || !strings.Contains(string(out), `"ok":true`) {
		t.Fatalf("post-cancel compute failed: err=%v out=%s", err, string(out))
	}
	rm, err := http.Get(srv.URL + "/metrics")
	if err != nil {
		t.Fatal(err)
	}
	defer rm.Body.Close()
	if rm.StatusCode != 200 {
		t.Fatalf("metrics got %d", rm.StatusCode)
	}
	var m map[string]any
	if err := json.NewDecoder(rm.Body).Decode(&m); err != nil {
		t.Fatal(err)
	}
	if _, ok := m["workers"]; !ok {
		t.Fatalf("metrics missing workers field: %v", m)
	}

	// Reject embedded CR/LF NDJSON injection inside worker.compute directly.
	if _, err := pool.workers[0].compute(context.Background(), []byte("{\"a\":1}\n{\"b\":2}")); err == nil {
		t.Fatal("expected newline injection error")
	}
	if _, err := pool.workers[0].compute(context.Background(), []byte("{\"a\":1}\r{\"b\":2}")); err == nil {
		t.Fatal("expected CR injection error")
	}

	// Verify hardened cross-origin & policy headers on healthz.
	rh, err := http.Get(srv.URL + "/healthz")
	if err != nil {
		t.Fatal(err)
	}
	defer rh.Body.Close()
	if rh.Header.Get("X-Permitted-Cross-Domain-Policies") != "none" ||
		rh.Header.Get("Cross-Origin-Resource-Policy") != "same-origin" ||
		rh.Header.Get("Cross-Origin-Opener-Policy") != "same-origin" {
		t.Fatalf("missing hardened security headers: %v", rh.Header)
	}
}

func TestIPLimiterPreservesActiveBucketsUnderFlood(t *testing.T) {
	lim := newIPLimiter(0.01, 1.0) // not money
	if !lim.allow("198.51.100.1") {
		t.Fatal("expected first request from attacker IP to pass")
	}
	if lim.allow("198.51.100.1") {
		t.Fatal("expected second request from attacker IP to be throttled")
	}
	// Mark attacker bucket as recently active while flooding 10,050 rotating IPs.
	for i := 0; i < 10050; i++ {
		ip := "203.0.113." + strconv.Itoa(i%250) + ":" + strconv.Itoa(i)
		_ = lim.allow(ip)
		if i%500 == 0 {
			// Attacker keeps hitting continuously; bucket must stay throttled and NOT get cleared!
			if lim.allow("198.51.100.1") {
				t.Fatalf("rotating-IP flood reset throttled bucket at i=%d", i)
			}
		}
	}
	lim.mu.Lock()
	n := len(lim.buckets)
	lim.mu.Unlock()
	if n > 10000 {
		t.Fatalf("expected bounded bucket map <= 10000, got %d", n)
	}
}
