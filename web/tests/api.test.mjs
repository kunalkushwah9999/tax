import test from "node:test";
import assert from "node:assert/strict";
import { ApiClient, makeIdempotencyKey } from "../src/api.js";

function mockResponse({ status, body, headers = {} }) {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  return {
    status,
    ok: status >= 200 && status < 300,
    headers: {
      get(name) {
        const wanted = name.toLowerCase();
        for (const [key, value] of Object.entries(headers)) {
          if (key.toLowerCase() === wanted) return value;
        }
        return null;
      },
    },
    text: async () => text,
  };
}

test("makeIdempotencyKey is same-origin safe and shape-stable", () => {
  const key = makeIdempotencyKey("req");
  assert.match(key, /^td_req_[0-9]+_[0-9]+_[a-z0-9]+$/);
  assert.ok(key.length <= 64);
});

test("ApiClient returns JSON data and same-origin credentials on success", async () => {
  const seen = [];
  globalThis.fetch = async (...args) => {
    seen.push(args);
    return mockResponse({ status: 200, body: { ok: true }, headers: { ETag: "\"v1\"" } });
  };
  const client = new ApiClient();
  const res = await client.request("GET", "/api/v1/me", { idempotent: true });
  assert.equal(res.data.ok, true);
  assert.equal(res.etag, "\"v1\"");
  assert.equal(seen[0][1].credentials, "same-origin");
  assert.match(seen[0][1].headers["Idempotency-Key"], /^td_req_/);
  delete globalThis.fetch;
});

test("ApiClient maps problem JSON without echoing raw server detail", async () => {
  globalThis.fetch = async () => mockResponse({
    status: 503,
    body: { code: "ENGINE_UNAVAILABLE", detail: "raw internal PAN ABCDE1234F and stack text" },
  });
  const client = new ApiClient();
  await assert.rejects(
    client.request("POST", "/api/v1/compute", { body: {} }),
    (err) => {
      assert.equal(err.code, "ENGINE_UNAVAILABLE");
      assert.equal(err.message, "ENGINE_UNAVAILABLE: The local engine is unavailable.");
      assert.doesNotMatch(err.message, /raw internal|ABCDE1234F/);
      assert.equal(err.problem.detail, "raw internal PAN ABCDE1234F and stack text");
      return true;
    },
  );
  delete globalThis.fetch;
});

test("ApiClient maps malformed success and unsafe problem codes safely", async () => {
  globalThis.fetch = async () => mockResponse({ status: 200, body: "<html>not json</html>" });
  const client = new ApiClient();
  await assert.rejects(client.request("GET", "/api/v1/me"), (err) => {
    assert.equal(err.code, "API_BAD_RESPONSE");
    assert.doesNotMatch(err.message, /not json/);
    return true;
  });

  globalThis.fetch = async () => mockResponse({ status: 400, body: { code: "bad code<script>", detail: "x" } });
  await assert.rejects(client.request("GET", "/api/v1/me"), (err) => {
    assert.equal(err.code, "API_ERROR");
    assert.equal(err.message, "API_ERROR: The entered data could not be accepted.");
    return true;
  });
  delete globalThis.fetch;
});
