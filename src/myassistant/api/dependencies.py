"""FastAPI dependencies shared by API routes."""

from typing import cast

from fastapi import Request

from myassistant.application.ports.model_catalog import ModelCatalogProvider


def get_model_catalog_provider(request: Request) -> ModelCatalogProvider:
    """Return the model catalogue adapter configured on the application."""
    provider = getattr(request.app.state, "model_catalog_provider", None)
    if provider is None:
        raise RuntimeError("The model catalogue provider has not been configured.")
    return cast(ModelCatalogProvider, provider)
