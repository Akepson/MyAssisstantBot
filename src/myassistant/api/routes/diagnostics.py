"""Authenticated, redacted support diagnostics for the local API."""

import platform
import sys
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request

from myassistant import __version__
from myassistant.api.dependencies import get_model_catalog_provider
from myassistant.api.schemas import DiagnosticsResponse
from myassistant.application.models.list_available_models import ListAvailableModels
from myassistant.application.ports.errors import LLMProviderError
from myassistant.application.ports.model_catalog import ModelCatalogProvider

router = APIRouter(prefix="/api/v1", tags=["diagnostics"])


def _operating_system() -> Literal["macOS", "Windows", "Linux", "Other"]:
    """Return only the OS family, never the machine name or OS release."""
    return {
        "Darwin": "macOS",
        "Windows": "Windows",
        "Linux": "Linux",
    }.get(platform.system(), "Other")  # type: ignore[return-value]


@router.get("/diagnostics", response_model=DiagnosticsResponse)
async def read_diagnostics(
    request: Request,
    provider: Annotated[ModelCatalogProvider, Depends(get_model_catalog_provider)],
) -> DiagnosticsResponse:
    """Return an opt-in report with coarse runtime details and provider availability."""
    try:
        models = await ListAvailableModels(provider).execute()
        provider_available = True
        model_count: int | None = len(models)
    except LLMProviderError:
        # Provider exception text can include host or request details; never export it.
        provider_available = False
        model_count = None

    persistence = request.app.state.persistence_manager.snapshot()
    return DiagnosticsResponse(
        generated_at=datetime.now(UTC),
        app_version=__version__,
        operating_system=_operating_system(),
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}",
        environment=request.app.state.diagnostics_environment,
        persistence_mode=persistence["persistence_mode"],
        default_model=request.app.state.diagnostics_default_model,
        model_provider_available=provider_available,
        installed_model_count=model_count,
    )
