import test from "node:test";
import assert from "node:assert/strict";

import { configureApiBaseUrl, resolveApiUrl } from "../src/api/client.ts";

test("web builds keep same-origin API paths by default", () => {
  assert.equal(resolveApiUrl("/health"), "/health");
});

test("desktop API requests are pinned to an IPv4 loopback origin", () => {
  configureApiBaseUrl("http://127.0.0.1:49152");
  assert.equal(resolveApiUrl("/api/v1/models"), "http://127.0.0.1:49152/api/v1/models");
});

test("desktop API base rejects non-loopback origins", () => {
  assert.throws(() => configureApiBaseUrl("http://192.168.1.10:8000"));
  assert.throws(() => configureApiBaseUrl("https://127.0.0.1:8000"));
  assert.throws(() => configureApiBaseUrl("http://127.0.0.1:8000/path"));
});

test("API path resolver rejects protocol-relative and absolute destinations", () => {
  assert.throws(() => resolveApiUrl("//example.com/api"));
  assert.throws(() => resolveApiUrl("https://example.com/api"));
});
