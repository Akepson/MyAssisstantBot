export type AssistantStreamEvent =
  | { type: "started"; model: string | null }
  | { type: "retrying"; attempt: number; maxAttempts: number; delaySeconds: number }
  | { type: "delta"; content: string }
  | { type: "completed"; content: string }
  | { type: "failed"; code: string; message: string; retryable: boolean };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function parseSseEventBlock(block: string): AssistantStreamEvent | null {
  let eventName = "message";
  const dataLines: string[] = [];

  for (const rawLine of block.split("\n")) {
    const line = rawLine.endsWith("\r") ? rawLine.slice(0, -1) : rawLine;
    if (line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).replace(/^ /, ""));
    }
  }

  if (dataLines.length === 0) return null;
  let payload: unknown;
  try {
    payload = JSON.parse(dataLines.join("\n"));
  } catch {
    throw new Error("The assistant stream contained invalid event data.");
  }
  if (!isRecord(payload)) return null;

  switch (eventName) {
    case "message.started":
      return {
        type: "started",
        model: typeof payload.model === "string" ? payload.model : null,
      };
    case "message.retrying":
      if (
        typeof payload.attempt !== "number"
        || typeof payload.max_attempts !== "number"
        || typeof payload.delay_seconds !== "number"
      ) return null;
      return {
        type: "retrying",
        attempt: payload.attempt,
        maxAttempts: payload.max_attempts,
        delaySeconds: payload.delay_seconds,
      };
    case "message.delta":
      return typeof payload.content === "string"
        ? { type: "delta", content: payload.content }
        : null;
    case "message.completed":
      return typeof payload.content === "string"
        ? { type: "completed", content: payload.content }
        : null;
    case "message.failed":
      if (typeof payload.message !== "string") return null;
      return {
        type: "failed",
        code: typeof payload.code === "string" ? payload.code : "provider_error",
        message: payload.message,
        retryable: payload.retryable === true,
      };
    default:
      return null;
  }
}
