"""FastAPI application factory."""

from fastapi import FastAPI

from myassistant import __version__
from myassistant.api.routes.health import router as health_router
from myassistant.api.routes.models import router as models_router
from myassistant.application.ports.model_catalog import ModelCatalogProvider
from myassistant.config.settings import get_settings
from myassistant.infrastructure.llm.ollama.provider import OllamaProvider
from myassistant.logging.setup import configure_logging


def create_app(
    *,
    model_catalog_provider: ModelCatalogProvider | None = None,
) -> FastAPI:
    """Build the API app from the current validated configuration.

    A provider can be injected by tests or by an alternate application runtime.
    """
    settings = get_settings()
    docs_enabled = settings.environment != "production"
    configure_logging(settings.log_level)

    application = FastAPI(
        title="MyAssisstantBot API",
        description="A local-first personal assistant API.",
        version=__version__,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    application.state.model_catalog_provider = (
        model_catalog_provider
        if model_catalog_provider is not None
        else OllamaProvider(host=settings.ollama_host)
    )
    application.include_router(health_router)
    application.include_router(models_router)
    return application


app = create_app()
