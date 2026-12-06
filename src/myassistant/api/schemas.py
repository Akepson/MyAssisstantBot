"""Public API response schemas."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Minimal health response that does not expose machine details."""

    status: Literal["ok"] = "ok"
    service: str = "myassistantbot"
    version: str


class AvailableModelResponse(BaseModel):
    """Provider-neutral metadata for one locally installed model."""

    name: str
    size_bytes: int | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None


class ModelsResponse(BaseModel):
    """Result returned by the local model catalogue endpoint."""

    models: list[AvailableModelResponse]
