package main

import (
	"bufio"
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"sync"
	"sync/atomic"
	"time"
)

const (
	maxLineBytes = 2 * 1024 * 1024 // 2 MiB bounded NDJSON frame
	maxPoolSize  = 64
)

// cppWorker manages one persistent C++20 tax_engine --daemon subprocess.
type cppWorker struct {
	mu     sync.Mutex
	bin    string
	params string
	cmd    *exec.Cmd
	proc   atomic.Pointer[os.Process]
	stdin  io.WriteCloser
	stdout *bufio.Reader
	alive  bool
}

func newCppWorker(bin, params string) (*cppWorker, error) {
	w := &cppWorker{bin: bin, params: params}
	if err := w.startLocked(); err != nil {
		return nil, err
	}
	return w, nil
}

func (w *cppWorker) startLocked() error {
	cmd := exec.Command(w.bin, "--params", w.params, "--daemon")
	inPipe, err := cmd.StdinPipe()
	if err != nil {
		return err
	}
	outPipe, err := cmd.StdoutPipe()
	if err != nil {
		_ = inPipe.Close()
		return err
	}
	if err := cmd.Start(); err != nil {
		_ = inPipe.Close()
		_ = outPipe.Close()
		return err
	}
	w.cmd = cmd
	w.proc.Store(cmd.Process)
	w.stdin = inPipe
	w.stdout = bufio.NewReaderSize(outPipe, 64*1024)
	w.alive = true

	// Confirm daemon answers PING before accepting traffic.
	resp, err := w.roundTripLocked([]byte(`{"op":"PING"}`))
	if err != nil || !bytes.Contains(resp, []byte(`"PONG"`)) {
		w.killLocked()
		return fmt.Errorf("worker ping failed: %v", err)
	}
	return nil
}

func (w *cppWorker) killLocked() {
	if w.stdin != nil {
		_ = w.stdin.Close()
		w.stdin = nil
	}
	if w.cmd != nil && w.cmd.Process != nil {
		_ = w.cmd.Process.Kill()
		_, _ = w.cmd.Process.Wait()
	}
	w.proc.Store(nil)
	w.cmd = nil
	w.stdout = nil
	w.alive = false
}

func (w *cppWorker) roundTripLocked(line []byte) ([]byte, error) {
	if !w.alive || w.stdin == nil || w.stdout == nil {
		return nil, errors.New("worker not alive")
	}
	if _, err := w.stdin.Write(line); err != nil {
		return nil, err
	}
	if _, err := w.stdin.Write([]byte{'\n'}); err != nil {
		return nil, err
	}
	var buf []byte
	for {
		frag, isPrefix, err := w.stdout.ReadLine()
		if err != nil {
			return nil, err
		}
		buf = append(buf, frag...)
		if len(buf) > maxLineBytes {
			return nil, errors.New("worker response exceeded max frame cap")
		}
		if !isPrefix {
			return buf, nil
		}
	}
}

func (w *cppWorker) compute(ctx context.Context, payload []byte) ([]byte, error) {
	// Reject embedded newlines to keep NDJSON framing strictly injection-free.
	if bytes.IndexByte(payload, '\n') >= 0 || bytes.IndexByte(payload, '\r') >= 0 {
		return nil, errors.New("newline forbidden in NDJSON payload")
	}
	type result struct {
		data []byte
		err  error
	}
	ch := make(chan result, 1)
	go func() {
		w.mu.Lock()
		defer w.mu.Unlock()
		if !w.alive {
			if err := w.startLocked(); err != nil {
				ch <- result{nil, err}
				return
			}
		}
		out, err := w.roundTripLocked(payload)
		if err != nil {
			// Crash isolation: recycle dead worker immediately once.
			w.killLocked()
			if err2 := w.startLocked(); err2 != nil {
				ch <- result{nil, err}
				return
			}
			out, err = w.roundTripLocked(payload)
			if err != nil {
				w.killLocked()
			}
		}
		ch <- result{out, err}
	}()

	select {
	case r := <-ch:
		return r.data, r.err
	case <-ctx.Done():
		// Race-free abort via atomic process pointer so a wedged daemon unblocks promptly.
		if p := w.proc.Load(); p != nil {
			_ = p.Kill()
		}
		return nil, ctx.Err()
	}
}

func (w *cppWorker) close() {
	w.mu.Lock()
	defer w.mu.Unlock()
	w.killLocked()
}

// WorkerPool distributes requests across N warm persistent C++20 daemon workers.
type WorkerPool struct {
	ch       chan *cppWorker
	workers  []*cppWorker
	calls    atomic.Uint64
	errors   atomic.Uint64
	inFlight atomic.Int64
}

func NewWorkerPool(bin, params string, size int) (*WorkerPool, error) {
	if size < 1 {
		size = 1
	} else if size > maxPoolSize {
		size = maxPoolSize
	}
	p := &WorkerPool{
		ch:      make(chan *cppWorker, size),
		workers: make([]*cppWorker, 0, size),
	}
	for i := 0; i < size; i++ {
		w, err := newCppWorker(bin, params)
		if err != nil {
			p.Close()
			return nil, err
		}
		p.workers = append(p.workers, w)
		p.ch <- w
	}
	return p, nil
}

func (p *WorkerPool) Compute(ctx context.Context, payload []byte) ([]byte, error) {
	p.inFlight.Add(1)
	defer p.inFlight.Add(-1)

	select {
	case w := <-p.ch:
		defer func() { p.ch <- w }()
		p.calls.Add(1)
		out, err := w.compute(ctx, payload)
		if err != nil {
			p.errors.Add(1)
		}
		return out, err
	case <-ctx.Done():
		p.errors.Add(1)
		return nil, ctx.Err()
	}
}

// ComputeBatch fans out up to 500 JSON cases concurrently across the C++20 pool.
func (p *WorkerPool) ComputeBatch(ctx context.Context, cases [][]byte) ([][]byte, []error, time.Duration) {
	t0 := time.Now()
	outs := make([][]byte, len(cases))
	errs := make([]error, len(cases))
	var wg sync.WaitGroup
	// Bound fan-out concurrency to 2x pool size to avoid goroutine bloat under bursts.
	sem := make(chan struct{}, max(1, len(p.workers)*2))
	for i, c := range cases {
		wg.Add(1)
		go func(idx int, raw []byte) {
			defer wg.Done()
			select {
			case sem <- struct{}{}:
				defer func() { <-sem }()
			case <-ctx.Done():
				errs[idx] = ctx.Err()
				return
			}
			outs[idx], errs[idx] = p.Compute(ctx, raw)
		}(i, c)
	}
	wg.Wait()
	return outs, errs, time.Since(t0)
}

func (p *WorkerPool) Close() {
	for _, w := range p.workers {
		w.close()
	}
}
