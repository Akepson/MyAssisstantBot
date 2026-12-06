"""Read-only model catalogue endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from myassistant.api.dependencies import get_model_catalog_provider
from myassistant.api.errors import provider_error_response
from myassistant.api.schemas import AvailableModelResponse, ModelsResponse
from myassistant.application.models.list_available_models import ListAvailableModels
from myassistant.application.ports.errors import LLMProviderError
from myassistant.application.ports.model_catalog import ModelCatalogProvider

router = APIRouter(prefix="/api/v1", tags=["models"])


@router.get("/models", response_model=ModelsResponse)
async def list_models(
    provider: Annotated[ModelCatalogProvider, Depends(get_model_catalog_provider)],
) -> ModelsResponse:
    """Return provider-neutral metadata for models installed locally."""
    try:
        models = await ListAvailableModels(provider).execute()
    except LLMProviderError as exc:
        raise provider_error_response(exc) from exc

    return ModelsResponse(
        models=[
            AvailableModelResponse(
                name=model.name,
                size_bytes=model.size_bytes,
                parameter_size=model.parameter_size,
                quantization_level=model.quantization_level,
            )
            for model in models
        ]
    )
