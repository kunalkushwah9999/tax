/** Same-origin API v1 client implementing Bearer auth, Idempotency-Key, If-Match, and safe Problem handling. */

let idemCounter = 1;

const SAFE_CODE_RE = /^[A-Z][A-Z0-9_]{2,39}$/;
const SAFE_STATUS_MESSAGES = {
  "400": "The entered data could not be accepted.",
  "401": "Sign in again to continue.",
  "403": "You do not have access to this record.",
  "404": "The requested record was not found.",
  "409": "The record changed elsewhere. Refresh and try again.",
  "412": "The record version changed. Reload the latest draft and try again.",
  "422": "The entered data could not be accepted.",
  "429": "Too many requests. Wait briefly and try again.",
  "500": "The local engine failed while processing the request.",
  "503": "The local engine is unavailable.",
};

export function makeIdempotencyKey(prefix = "ui") {
  idemCounter += 1;
  const rand = Math.random().toString(36).slice(2, 10); // not money
  return `td_${prefix}_${Date.now()}_${idemCounter}_${rand}`.replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 64);
}

function safeProblemCode(data) {
  const code = data && typeof data === "object" ? data.code : null;
  return typeof code === "string" && SAFE_CODE_RE.test(code) ? code : "API_ERROR";
}

function messageForStatus(status) {
  return SAFE_STATUS_MESSAGES[String(status)] || "The request could not be completed.";
}

function makeRequestError(data, status) {
  const code = safeProblemCode(data);
  const err = new Error(`${code}: ${messageForStatus(status)}`);
  err.code = code;
  err.problem = data && typeof data === "object" ? data : null;
  err.status = status;
  return err;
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

    const text = await resp.text();
    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = null;
      }
    }
    if (!resp.ok) {
      throw makeRequestError(data, resp.status);
    }
    if (data === null) {
      throw makeRequestError({ code: "API_BAD_RESPONSE" }, resp.status);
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
