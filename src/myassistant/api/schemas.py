"""Public API response schemas."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Minimal health response that does not expose machine details."""

    status: Literal["ok"] = "ok"
    service: str = "myassistantbot"
    version: str
