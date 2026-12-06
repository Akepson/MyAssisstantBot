"""FastAPI application factory."""

from fastapi import FastAPI

from myassistant import __version__
from myassistant.api.routes.health import router as health_router
from myassistant.config.settings import get_settings
from myassistant.logging.setup import configure_logging


def create_app() -> FastAPI:
    """Build the API app from the current validated configuration."""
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
    application.include_router(health_router)
    return application


app = create_app()
