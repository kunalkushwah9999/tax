package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"flag"
	"io"
	"log"
	"mime"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
)

const (
	maxBodyBytes  = 256 * 1024 // 256 KiB single compute
	maxBatchBytes = 2 * 1024 * 1024
	maxBatchItems = 500
)

type rateBucket struct {
	tokens float64 // not money
	last   time.Time
}

type ipLimiter struct {
	mu      sync.Mutex
	rate    float64 // not money
	burst   float64 // not money
	buckets map[string]*rateBucket
}

func newIPLimiter(reqPerSec, burst float64) *ipLimiter { // not money
	return &ipLimiter{rate: reqPerSec, burst: burst, buckets: make(map[string]*rateBucket)}
}

func (l *ipLimiter) allow(ip string) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	now := time.Now()
	b, ok := l.buckets[ip]
	if !ok {
		if len(l.buckets) >= 10000 {
			for k, v := range l.buckets {
				if now.Sub(v.last) > 60*time.Second {
					delete(l.buckets, k)
				}
			}
			// If still full with active IPs, evict a single entry with oldest timestamp rather than clearing all throttled callers.
			for len(l.buckets) >= 10000 {
				var oldestKey string
				var oldestAt time.Time
				first := true
				for k, v := range l.buckets {
					if first || v.last.Before(oldestAt) {
						oldestKey, oldestAt, first = k, v.last, false
					}
				}
				if oldestKey == "" {
					break
				}
				delete(l.buckets, oldestKey)
			}
		}
		b = &rateBucket{tokens: l.burst, last: now}
		l.buckets[ip] = b
	}
	elapsed := now.Sub(b.last).Seconds()
	b.last = now
	b.tokens += elapsed * l.rate
	if b.tokens > l.burst {
		b.tokens = l.burst
	}
	if b.tokens < 1.0 { // not money
		return false
	}
	b.tokens -= 1.0 // not money
	return true
}

type Gateway struct {
	pool    *WorkerPool
	limiter *ipLimiter
	reqs    atomic.Uint64
	errs    atomic.Uint64
}

func setSecurityHeaders(w http.ResponseWriter) {
	h := w.Header()
	h.Set("Content-Type", "application/json; charset=utf-8")
	h.Set("X-Content-Type-Options", "nosniff")
	h.Set("Cache-Control", "no-store")
	h.Set("Referrer-Policy", "no-referrer")
	h.Set("X-Frame-Options", "DENY")
	h.Set("X-Permitted-Cross-Domain-Policies", "none")
	h.Set("Cross-Origin-Resource-Policy", "same-origin")
	h.Set("Cross-Origin-Opener-Policy", "same-origin")
	h.Set("X-Engine", "cpp20-int128-via-go")
}

func writeJSONError(w http.ResponseWriter, status int, code, msg string) {
	setSecurityHeaders(w)
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(map[string]any{
		"ok":    false,
		"code":  code,
		"error": msg,
	})
}

func clientIP(r *http.Request) string {
	// Never trust spoofable X-Forwarded-For directly; key on socket remote address.
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		return r.RemoteAddr
	}
	return host
}

func compactSingleJSON(raw []byte) ([]byte, error) {
	var buf bytes.Buffer
	if err := json.Compact(&buf, raw); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

func isJSONMediaType(r *http.Request) bool {
	mt, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	return err == nil && mt == "application/json"
}

func (g *Gateway) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		setSecurityHeaders(w)
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok":     true,
			"engine": "autoca_cpp20_int128",
			"draft":  true,
		})
	})
	mux.HandleFunc("GET /metrics", func(w http.ResponseWriter, r *http.Request) {
		setSecurityHeaders(w)
		_ = json.NewEncoder(w).Encode(map[string]any{
			"requests_total":   g.reqs.Load(),
			"errors_total":     g.errs.Load(),
			"engine_calls":     g.pool.calls.Load(),
			"engine_errors":    g.pool.errors.Load(),
			"engine_in_flight": g.pool.inFlight.Load(),
			"workers":          len(g.pool.workers),
		})
	})
	mux.HandleFunc("POST /api/v3/compute", func(w http.ResponseWriter, r *http.Request) {
		g.reqs.Add(1)
		if !g.limiter.allow(clientIP(r)) {
			g.errs.Add(1)
			writeJSONError(w, http.StatusTooManyRequests, "RATE_LIMITED", "Too many requests")
			return
		}
		if !isJSONMediaType(r) {
			g.errs.Add(1)
			writeJSONError(w, http.StatusUnsupportedMediaType, "UNSUPPORTED_MEDIA_TYPE", "application/json required")
			return
		}
		body, err := io.ReadAll(io.LimitReader(r.Body, maxBodyBytes+1))
		if err != nil || len(body) > maxBodyBytes {
			g.errs.Add(1)
			writeJSONError(w, http.StatusRequestEntityTooLarge, "BODY_TOO_LARGE", "Payload exceeds 256 KiB cap")
			return
		}
		compact, err := compactSingleJSON(body)
		if err != nil || len(compact) == 0 || compact[0] != '{' {
			g.errs.Add(1)
			writeJSONError(w, http.StatusBadRequest, "INVALID_JSON", "Body must be a valid JSON object")
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		out, err := g.pool.Compute(ctx, compact)
		if err != nil {
			g.errs.Add(1)
			writeJSONError(w, http.StatusGatewayTimeout, "ENGINE_ERROR", "Compute worker failed or timed out")
			return
		}
		setSecurityHeaders(w)
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write(out)
		_, _ = w.Write([]byte{'\n'})
	})
	mux.HandleFunc("POST /api/v3/batch", func(w http.ResponseWriter, r *http.Request) {
		g.reqs.Add(1)
		if !g.limiter.allow(clientIP(r)) {
			g.errs.Add(1)
			writeJSONError(w, http.StatusTooManyRequests, "RATE_LIMITED", "Too many requests")
			return
		}
		if !isJSONMediaType(r) {
			g.errs.Add(1)
			writeJSONError(w, http.StatusUnsupportedMediaType, "UNSUPPORTED_MEDIA_TYPE", "application/json required")
			return
		}
		body, err := io.ReadAll(io.LimitReader(r.Body, maxBatchBytes+1))
		if err != nil || len(body) > maxBatchBytes {
			g.errs.Add(1)
			writeJSONError(w, http.StatusRequestEntityTooLarge, "BODY_TOO_LARGE", "Batch exceeds 2 MiB cap")
			return
		}
		var req struct {
			Cases []json.RawMessage `json:"cases"`
		}
		if err := json.Unmarshal(body, &req); err != nil || len(req.Cases) == 0 || len(req.Cases) > maxBatchItems {
			g.errs.Add(1)
			writeJSONError(w, http.StatusBadRequest, "INVALID_BATCH", "cases must contain 1..500 JSON objects")
			return
		}
		compactCases := make([][]byte, len(req.Cases))
		for i, c := range req.Cases {
			cc, err := compactSingleJSON(c)
			if err != nil || len(cc) == 0 || cc[0] != '{' {
				g.errs.Add(1)
				writeJSONError(w, http.StatusBadRequest, "INVALID_CASE_JSON", "Each case must be a JSON object")
				return
			}
			compactCases[i] = cc
		}
		ctx, cancel := context.WithTimeout(r.Context(), 15*time.Second)
		defer cancel()
		outs, errs, elapsed := g.pool.ComputeBatch(ctx, compactCases)
		results := make([]json.RawMessage, len(outs))
		failed := 0
		for i := range outs {
			if errs[i] != nil {
				failed++
				results[i] = json.RawMessage(`{"ok":false,"code":"WORKER_ERROR"}`)
			} else {
				results[i] = json.RawMessage(outs[i])
			}
		}
		setSecurityHeaders(w)
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok":              failed == 0,
			"draft_only":      true,
			"ca_approved":     false,
			"benchmark_label": "NOT_REPRESENTATIVE",
			"total_cases":     len(outs),
			"failed_cases":    failed,
			"elapsed_us":      elapsed.Microseconds(),
			"results":         results,
		})
	})
	return mux
}

func main() {
	addr := flag.String("addr", "127.0.0.1:8796", "listen address (loopback recommended)")
	bin := flag.String("bin", filepath.Join("..", "..", "autoca", "cpp_engine", "tax_engine"), "path to C++20 tax_engine binary")
	params := flag.String("params", filepath.Join("..", "..", "autoca", "cpp_engine", "params_fy2526.json"), "path to params JSON")
	workers := flag.Int("workers", 4, "persistent C++20 worker count")
	flag.Parse()

	pool, err := NewWorkerPool(*bin, *params, *workers)
	if err != nil {
		log.Fatalf("failed to start C++20 worker pool: %v", err)
	}
	defer pool.Close()

	gw := &Gateway{pool: pool, limiter: newIPLimiter(500.0, 1000.0)} // not money
	srv := &http.Server{
		Addr:              *addr,
		Handler:           gw.Handler(),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      20 * time.Second,
		IdleTimeout:       60 * time.Second,
		MaxHeaderBytes:    32 * 1024,
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	go func() {
		<-ctx.Done()
		drainCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		log.Printf("taxdesk go gateway draining on shutdown signal")
		if err := srv.Shutdown(drainCtx); err != nil {
			log.Printf("graceful shutdown error: %v", err)
		}
	}()

	log.Printf("taxdesk go gateway listening on %s (%d warm C++20 workers)", *addr, *workers)
	if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		log.Fatalf("server error: %v", err)
	}
}
