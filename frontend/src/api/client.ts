import { parseSseEventBlock } from "./sse";
import type { AssistantStreamEvent } from "./sse";

export interface HealthResponse {
  status: "ok";
  service: "akepson";
  version: string;
}

export interface AvailableModel {
  name: string;
  size_bytes?: number | null;
  parameter_size?: string | null;
  quantization_level?: string | null;
}

export interface ConversationMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  model: string;
  created_at: string;
  updated_at: string;
  message_count: number;
  is_active: boolean;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ConversationMessage[];
}

interface ModelsResponse {
  models: AvailableModel[];
}

interface ConversationsResponse {
  conversations: ConversationSummary[];
}

interface CreatedConversation {
  id: string;
  model: string;
  created_at: string;
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "ApiError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isHealthResponse(value: unknown): value is HealthResponse {
  return isRecord(value)
    && value.status === "ok"
    && value.service === "akepson"
    && typeof value.version === "string";
}

function isAvailableModel(value: unknown): value is AvailableModel {
  if (!isRecord(value) || typeof value.name !== "string") return false;
  const optionalFields = ["size_bytes", "parameter_size", "quantization_level"] as const;
  return optionalFields.every((field) => {
    const fieldValue = value[field];
    if (fieldValue === undefined || fieldValue === null) return true;
    return field === "size_bytes"
      ? typeof fieldValue === "number"
      : typeof fieldValue === "string";
  });
}

function isModelsResponse(value: unknown): value is ModelsResponse {
  return isRecord(value)
    && Array.isArray(value.models)
    && value.models.every(isAvailableModel);
}

function isConversationSummary(value: unknown): value is ConversationSummary {
  return isRecord(value)
    && typeof value.id === "string"
    && typeof value.title === "string"
    && typeof value.model === "string"
    && typeof value.created_at === "string"
    && typeof value.updated_at === "string"
    && typeof value.message_count === "number"
    && typeof value.is_active === "boolean";
}

function isConversationMessage(value: unknown): value is ConversationMessage {
  return isRecord(value)
    && (value.role === "user" || value.role === "assistant")
    && typeof value.content === "string";
}

function isConversationDetail(value: unknown): value is ConversationDetail {
  if (!isRecord(value) || !isConversationSummary(value)) return false;
  const messages = (value as Record<string, unknown>).messages;
  return Array.isArray(messages) && messages.every(isConversationMessage);
}

function isConversationsResponse(value: unknown): value is ConversationsResponse {
  return isRecord(value)
    && Array.isArray(value.conversations)
    && value.conversations.every(isConversationSummary);
}

function isCreatedConversation(value: unknown): value is CreatedConversation {
  return isRecord(value)
    && typeof value.id === "string"
    && typeof value.model === "string"
    && typeof value.created_at === "string";
}

async function responseError(response: Response): Promise<ApiError> {
  let message = `The request failed (HTTP ${response.status}).`;
  try {
    const payload: unknown = await response.json();
    if (isRecord(payload) && isRecord(payload.detail)) {
      if (typeof payload.detail.message === "string") message = payload.detail.message;
    } else if (isRecord(payload) && typeof payload.detail === "string") {
      message = payload.detail;
    }
  } catch {
    // Keep the status-based message when the server does not return JSON.
  }
  return new ApiError(message, response.status);
}

async function readJson<T>(
  response: Response,
  isExpected: (value: unknown) => value is T,
  description: string,
): Promise<T> {
  if (!response.ok) throw await responseError(response);
  const payload: unknown = await response.json();
  if (!isExpected(payload)) {
    throw new ApiError(`The local API returned an unexpected ${description} response.`, response.status);
  }
  return payload;
}

function authenticatedHeaders(token: string, accept = "application/json"): HeadersInit {
  return {
    Accept: accept,
    Authorization: `Bearer ${token}`,
  };
}

export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch("/health", {
    headers: { Accept: "application/json" },
    signal,
  });
  return readJson(response, isHealthResponse, "health");
}

export async function listModels(token: string): Promise<AvailableModel[]> {
  const response = await fetch("/api/v1/models", {
    headers: authenticatedHeaders(token),
  });
  const payload = await readJson(response, isModelsResponse, "model catalogue");
  return payload.models;
}

export async function listConversations(token: string): Promise<ConversationSummary[]> {
  const response = await fetch("/api/v1/conversations", {
    headers: authenticatedHeaders(token),
  });
  const payload = await readJson(response, isConversationsResponse, "conversation list");
  return payload.conversations;
}

export async function createConversation(
  token: string,
  model: string,
): Promise<CreatedConversation> {
  const response = await fetch("/api/v1/conversations", {
    method: "POST",
    headers: {
      ...authenticatedHeaders(token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ model }),
  });
  return readJson(response, isCreatedConversation, "created conversation");
}

export async function getConversation(
  token: string,
  conversationId: string,
): Promise<ConversationDetail> {
  const response = await fetch(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}`,
    { headers: authenticatedHeaders(token) },
  );
  return readJson(response, isConversationDetail, "conversation");
}

export async function deleteConversation(
  token: string,
  conversationId: string,
): Promise<void> {
  const response = await fetch(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}`,
    {
      method: "DELETE",
      headers: authenticatedHeaders(token),
    },
  );
  if (!response.ok) throw await responseError(response);
}

export async function streamMessage(
  token: string,
  conversationId: string,
  content: string,
  signal: AbortSignal,
  onEvent: (event: AssistantStreamEvent) => void,
): Promise<void> {
  const response = await fetch(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: "POST",
      headers: {
        ...authenticatedHeaders(token, "text/event-stream"),
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ content }),
      signal,
    },
  );
  if (!response.ok) throw await responseError(response);
  if (!response.body) {
    throw new ApiError("The browser cannot read the assistant response stream.", response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const result = await reader.read();
      buffer += decoder.decode(result.value ?? new Uint8Array(), { stream: !result.done });

      let boundary = /\r?\n\r?\n/.exec(buffer);
      while (boundary) {
        const block = buffer.slice(0, boundary.index);
        buffer = buffer.slice(boundary.index + boundary[0].length);
        const event = parseSseEventBlock(block);
        if (event) onEvent(event);
        boundary = /\r?\n\r?\n/.exec(buffer);
      }

      if (result.done) break;
    }

    if (buffer.trim()) {
      const event = parseSseEventBlock(buffer);
      if (event) onEvent(event);
    }
  } finally {
    reader.releaseLock();
  }
}
