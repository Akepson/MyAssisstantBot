import { parseSseEventBlock } from "./sse.ts";
import type { AssistantStreamEvent } from "./sse.ts";

let configuredApiBaseUrl = "";

export function configureApiBaseUrl(baseUrl: string): void {
  let parsed: URL;
  try {
    parsed = new URL(baseUrl);
  } catch {
    throw new Error("The desktop backend returned an invalid local API address.");
  }
  if (
    parsed.protocol !== "http:"
    || parsed.hostname !== "127.0.0.1"
    || parsed.username !== ""
    || parsed.password !== ""
    || parsed.pathname !== "/"
    || parsed.search !== ""
    || parsed.hash !== ""
  ) {
    throw new Error("The desktop backend address must be a plain 127.0.0.1 HTTP origin.");
  }
  configuredApiBaseUrl = parsed.origin;
}

export function resolveApiUrl(path: string): string {
  if (!path.startsWith("/") || path.startsWith("//")) {
    throw new Error("API requests must use an absolute local path.");
  }
  return `${configuredApiBaseUrl}${path}`;
}

async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  return fetch(resolveApiUrl(path), init);
}


export interface HealthResponse {
  status: "ok";
  service: "akepson";
  version: string;
}

export interface DiagnosticsReport {
  schema_version: 1;
  generated_at: string;
  app_version: string;
  operating_system: "macOS" | "Windows" | "Linux" | "Other";
  python_version: string;
  environment: "development" | "test" | "production";
  persistence_mode: "ephemeral" | "local";
  default_model: string;
  model_provider_available: boolean;
  installed_model_count: number | null;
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


export type MemoryCategory = "preference" | "personal_context" | "project" | "other";

export interface PersistenceSettings {
  persistence_mode: "ephemeral" | "local";
  configuration_source: "saved" | "environment" | "default";
  change_requires_restart: false;
  local_history_available: boolean;
}

export interface LocalHistoryDeletion {
  persistence_mode: "ephemeral";
  configuration_source: "saved";
  conversations_deleted: number;
  database_file_removed: boolean;
}

export interface MemoryItem {
  id: string;
  content: string;
  category: MemoryCategory;
  created_at: string;
  updated_at: string;
  consented_at: string;
  provenance: "user_confirmed";
}

export interface MemoryList {
  memories: MemoryItem[];
  database_available: boolean;
}

export interface MemoryDeletion {
  memories_deleted: number;
  database_file_removed: boolean;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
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

function isDiagnosticsReport(value: unknown): value is DiagnosticsReport {
  return isRecord(value)
    && value.schema_version === 1
    && typeof value.generated_at === "string"
    && typeof value.app_version === "string"
    && (value.operating_system === "macOS"
      || value.operating_system === "Windows"
      || value.operating_system === "Linux"
      || value.operating_system === "Other")
    && typeof value.python_version === "string"
    && (value.environment === "development"
      || value.environment === "test"
      || value.environment === "production")
    && (value.persistence_mode === "ephemeral" || value.persistence_mode === "local")
    && typeof value.default_model === "string"
    && typeof value.model_provider_available === "boolean"
    && (value.installed_model_count === null
      || (typeof value.installed_model_count === "number"
        && Number.isInteger(value.installed_model_count)
        && value.installed_model_count >= 0));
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


function isPersistenceSettings(value: unknown): value is PersistenceSettings {
  return isRecord(value)
    && (value.persistence_mode === "ephemeral" || value.persistence_mode === "local")
    && (value.configuration_source === "saved"
      || value.configuration_source === "environment"
      || value.configuration_source === "default")
    && value.change_requires_restart === false
    && typeof value.local_history_available === "boolean";
}

function isMemoryItem(value: unknown): value is MemoryItem {
  return isRecord(value)
    && typeof value.id === "string"
    && typeof value.content === "string"
    && (value.category === "preference"
      || value.category === "personal_context"
      || value.category === "project"
      || value.category === "other")
    && typeof value.created_at === "string"
    && typeof value.updated_at === "string"
    && typeof value.consented_at === "string"
    && value.provenance === "user_confirmed";
}

function isMemoryList(value: unknown): value is MemoryList {
  return isRecord(value)
    && Array.isArray(value.memories)
    && value.memories.every(isMemoryItem)
    && typeof value.database_available === "boolean";
}

function isLocalHistoryDeletion(value: unknown): value is LocalHistoryDeletion {
  return isRecord(value)
    && value.persistence_mode === "ephemeral"
    && value.configuration_source === "saved"
    && typeof value.conversations_deleted === "number"
    && typeof value.database_file_removed === "boolean";
}

function isMemoryDeletion(value: unknown): value is MemoryDeletion {
  return isRecord(value)
    && typeof value.memories_deleted === "number"
    && typeof value.database_file_removed === "boolean";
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
  const response = await apiFetch("/health", {
    headers: { Accept: "application/json" },
    signal,
  });
  return readJson(response, isHealthResponse, "health");
}

export async function getDiagnostics(token: string): Promise<DiagnosticsReport> {
  const response = await apiFetch("/api/v1/diagnostics", {
    headers: authenticatedHeaders(token),
  });
  return readJson(response, isDiagnosticsReport, "diagnostics");
}

export async function listModels(token: string): Promise<AvailableModel[]> {
  const response = await apiFetch("/api/v1/models", {
    headers: authenticatedHeaders(token),
  });
  const payload = await readJson(response, isModelsResponse, "model catalogue");
  return payload.models;
}

export async function listConversations(token: string): Promise<ConversationSummary[]> {
  const response = await apiFetch("/api/v1/conversations", {
    headers: authenticatedHeaders(token),
  });
  const payload = await readJson(response, isConversationsResponse, "conversation list");
  return payload.conversations;
}

export async function createConversation(
  token: string,
  model: string,
): Promise<CreatedConversation> {
  const response = await apiFetch("/api/v1/conversations", {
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
  const response = await apiFetch(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}`,
    { headers: authenticatedHeaders(token) },
  );
  return readJson(response, isConversationDetail, "conversation");
}

export async function deleteConversation(
  token: string,
  conversationId: string,
): Promise<void> {
  const response = await apiFetch(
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
  const response = await apiFetch(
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


export async function renameConversation(
  token: string,
  conversationId: string,
  title: string,
): Promise<ConversationSummary> {
  const response = await apiFetch(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}`,
    {
      method: "PATCH",
      headers: {
        ...authenticatedHeaders(token),
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ title }),
    },
  );
  return readJson(response, isConversationSummary, "renamed conversation");
}

async function readExport(response: Response): Promise<Blob> {
  if (!response.ok) throw await responseError(response);
  return response.blob();
}

export async function exportConversation(
  token: string,
  conversationId: string,
): Promise<Blob> {
  const response = await apiFetch(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/export`,
    { headers: authenticatedHeaders(token, "application/json") },
  );
  return readExport(response);
}

export async function exportAllConversations(token: string): Promise<Blob> {
  const response = await apiFetch("/api/v1/conversations/export", {
    headers: authenticatedHeaders(token, "application/json"),
  });
  return readExport(response);
}

export async function getPersistenceSettings(token: string): Promise<PersistenceSettings> {
  const response = await apiFetch("/api/v1/settings", {
    headers: authenticatedHeaders(token),
  });
  return readJson(response, isPersistenceSettings, "privacy settings");
}

export async function updatePersistenceMode(
  token: string,
  persistenceMode: "ephemeral" | "local",
): Promise<PersistenceSettings> {
  const response = await apiFetch("/api/v1/settings/persistence", {
    method: "PUT",
    headers: {
      ...authenticatedHeaders(token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ persistence_mode: persistenceMode }),
  });
  return readJson(response, isPersistenceSettings, "updated privacy settings");
}

export async function deleteLocalHistory(token: string): Promise<LocalHistoryDeletion> {
  const response = await apiFetch("/api/v1/settings/persistence/history", {
    method: "DELETE",
    headers: authenticatedHeaders(token),
  });
  return readJson(response, isLocalHistoryDeletion, "local-history deletion");
}

export async function listMemories(token: string): Promise<MemoryList> {
  const response = await apiFetch("/api/v1/memories", {
    headers: authenticatedHeaders(token),
  });
  return readJson(response, isMemoryList, "memory list");
}

export async function createMemory(
  token: string,
  content: string,
  category: MemoryCategory,
): Promise<MemoryItem> {
  const response = await apiFetch("/api/v1/memories", {
    method: "POST",
    headers: {
      ...authenticatedHeaders(token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ content, category, consent_confirmed: true }),
  });
  return readJson(response, isMemoryItem, "created memory");
}

export async function updateMemory(
  token: string,
  memoryId: string,
  content: string,
  category: MemoryCategory,
): Promise<MemoryItem> {
  const response = await apiFetch(`/api/v1/memories/${encodeURIComponent(memoryId)}`, {
    method: "PUT",
    headers: {
      ...authenticatedHeaders(token),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ content, category, consent_confirmed: true }),
  });
  return readJson(response, isMemoryItem, "updated memory");
}

export async function deleteMemory(token: string, memoryId: string): Promise<void> {
  const response = await apiFetch(`/api/v1/memories/${encodeURIComponent(memoryId)}`, {
    method: "DELETE",
    headers: authenticatedHeaders(token),
  });
  if (!response.ok) throw await responseError(response);
}

export async function exportMemories(token: string): Promise<Blob> {
  const response = await apiFetch("/api/v1/memories/export", {
    headers: authenticatedHeaders(token, "application/json"),
  });
  return readExport(response);
}

export async function deleteAllMemories(token: string): Promise<MemoryDeletion> {
  const response = await apiFetch("/api/v1/memories", {
    method: "DELETE",
    headers: authenticatedHeaders(token),
  });
  return readJson(response, isMemoryDeletion, "memory deletion");
}
