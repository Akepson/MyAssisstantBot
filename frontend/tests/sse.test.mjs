import assert from "node:assert/strict";
import { test } from "node:test";

import { parseSseEventBlock } from "../src/api/sse.ts";

test("parses a delta event", () => {
  assert.deepEqual(
    parseSseEventBlock('event: message.delta\ndata: {"content":"Hello"}'),
    { type: "delta", content: "Hello" },
  );
});

test("joins multi-line data fields and handles CRLF boundaries", () => {
  assert.deepEqual(
    parseSseEventBlock('event: message.delta\r\ndata: {"content":\r\ndata: "Hello"}\r\n'),
    { type: "delta", content: "Hello" },
  );
});

test("parses provider retry metadata", () => {
  assert.deepEqual(
    parseSseEventBlock(
      'event: message.retrying\ndata: {"attempt":2,"max_attempts":2,"delay_seconds":0.5}',
    ),
    { type: "retrying", attempt: 2, maxAttempts: 2, delaySeconds: 0.5 },
  );
});

test("ignores comments and unknown event types", () => {
  assert.equal(parseSseEventBlock(": keepalive\n\nevent: other\ndata: {}"), null);
});

test("rejects malformed JSON event data", () => {
  assert.throws(
    () => parseSseEventBlock("event: message.delta\ndata: {invalid"),
    /invalid event data/,
  );
});

test("parses terminal provider failures without inventing retryability", () => {
  assert.deepEqual(
    parseSseEventBlock('event: message.failed\ndata: {"code":"provider_unavailable","message":"Offline"}'),
    { type: "failed", code: "provider_unavailable", message: "Offline", retryable: false },
  );
});
