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

interface ModelsResponse {
  models: AvailableModel[];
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

export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch("/health", {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw await responseError(response);
  const payload: unknown = await response.json();
  if (!isHealthResponse(payload)) {
    throw new ApiError("The local API returned an unexpected health response.", response.status);
  }
  return payload;
}

export async function listModels(token: string): Promise<AvailableModel[]> {
  const response = await fetch("/api/v1/models", {
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${token}`,
    },
  });
  if (!response.ok) throw await responseError(response);
  const payload: unknown = await response.json();
  if (!isModelsResponse(payload)) {
    throw new ApiError("The local API returned an unexpected model catalogue response.", response.status);
  }
  return payload.models;
}
