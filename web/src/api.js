/** Same-origin API v1 client implementing Bearer auth, Idempotency-Key, If-Match, and Problem handling. */

let idemCounter = 1;

export function makeIdempotencyKey(prefix = "ui") {
  idemCounter += 1;
  const rand = Math.random().toString(36).slice(2, 10); // not money
  return `td_${prefix}_${Date.now()}_${idemCounter}_${rand}`.replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 64);
}

export class ApiClient {
  constructor() {
    this.token = null;
  }

  setToken(token) {
    this.token = token || null;
  }

  async request(method, path, { body = undefined, ifMatch = null, idempotent = false } = {}) {
    const headers = {
      "Accept": "application/json",
    };
    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }
    if (ifMatch !== null) {
      headers["If-Match"] = `"v${ifMatch}"`;
    }
    if (idempotent) {
      headers["Idempotency-Key"] = makeIdempotencyKey("req");
    }
    let payloadStr = undefined;
    if (body !== undefined) {
      headers["Content-Type"] = "application/json; charset=utf-8";
      payloadStr = JSON.stringify(body);
    }

    const resp = await fetch(path, {
      method,
      headers,
      body: payloadStr,
      credentials: "same-origin",
    });

    const etag = resp.headers.get("ETag");
    if (resp.status === 204) {
      return { ok: true, status: 204, data: null, etag };
    }
    const data = await resp.json();
    if (!resp.ok) {
      const code = data?.code || "API_ERROR";
      const detail = data?.detail || resp.statusText;
      const err = new Error(`${code}: ${detail}`);
      err.problem = data;
      err.status = resp.status;
      throw err;
    }
    return { ok: true, status: resp.status, data, etag };
  }

  async downloadBlob(path) {
    const headers = {};
    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }
    const resp = await fetch(path, {
      method: "GET",
      headers,
      credentials: "same-origin",
    });
    if (!resp.ok) {
      let detail = resp.statusText;
      try {
        const errData = await resp.json();
        detail = `${errData?.code || "API_ERROR"}: ${errData?.detail || detail}`;
      } catch {
        // non-JSON error
      }
      const err = new Error(detail);
      err.status = resp.status;
      throw err;
    }
    const blob = await resp.blob();
    return { ok: true, status: resp.status, blob, contentType: resp.headers.get("Content-Type") || "application/octet-stream" };
  }
}
