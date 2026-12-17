"""FastAPI application factory."""

import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from myassistant import __version__
from myassistant.api.routes.conversations import router as conversations_router
from myassistant.api.routes.diagnostics import router as diagnostics_router
from myassistant.api.routes.health import router as health_router
from myassistant.api.routes.memories import router as memories_router
from myassistant.api.routes.models import router as models_router
from myassistant.api.routes.settings import router as settings_router
from myassistant.api.security import (
    TAURI_APP_ORIGINS,
    ApiTokenMiddleware,
    RequestBodySizeLimitMiddleware,
    SameOriginMiddleware,
)
from myassistant.application.conversations.session_service import ConversationSessionService
from myassistant.application.ports.llm_provider import LLMProvider
from myassistant.application.ports.model_catalog import ModelCatalogProvider
from myassistant.application.ports.model_context import ModelContextProvider
from myassistant.config.persistence_preferences import PersistencePreferencesStore
from myassistant.config.settings import Settings, get_settings
from myassistant.infrastructure.llm.ollama.provider import OllamaProvider
from myassistant.infrastructure.persistence.manager import PersistenceModeManager
from myassistant.infrastructure.persistence.memory_manager import MemoryStoreManager
from myassistant.infrastructure.persistence.sqlite.database import SQLiteDatabase
from myassistant.infrastructure.persistence.sqlite.repository import SQLiteConversationRepository
from myassistant.logging.setup import configure_logging

logger = logging.getLogger(__name__)
WEB_DIRECTORY = Path(__file__).resolve().parent.parent / "web"
LOCAL_ALLOWED_HOSTS = ["127.0.0.1", "localhost"]


def create_app(
    *,
    model_catalog_provider: ModelCatalogProvider | None = None,
    llm_provider: LLMProvider | None = None,
    model_context_provider: ModelContextProvider | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    """Build the API app from validated settings and provider adapters.

    Providers and settings can be injected by tests or by another local runtime.
    """
    active_settings = settings if settings is not None else get_settings()
    docs_enabled = active_settings.environment != "production"
    configure_logging(active_settings.log_level)

    configured_token = (
        active_settings.api_token.get_secret_value()
        if active_settings.api_token is not None
        else None
    )
    generated_token = configured_token is None and active_settings.environment != "test"
    access_token = (
        configured_token
        if configured_token is not None
        else secrets.token_urlsafe(32)
        if generated_token
        else None
    )

    preferences = PersistencePreferencesStore(active_settings.persistence_settings_path)
    saved_mode = preferences.load()
    configuration_source: Literal["saved", "environment", "default"]
    if saved_mode is not None:
        persistence_mode = saved_mode
        configuration_source = "saved"
    elif active_settings.persistence_mode is not None:
        persistence_mode = active_settings.persistence_mode
        configuration_source = "environment"
    else:
        persistence_mode = "ephemeral"
        configuration_source = "default"

    database: SQLiteDatabase | None = None
    repository: SQLiteConversationRepository | None = None
    if persistence_mode == "local":
        database = SQLiteDatabase(active_settings.database_path)
        try:
            database.upgrade_schema()
        except Exception:
            database.close()
            raise
        repository = SQLiteConversationRepository(database)

    memory_store = MemoryStoreManager(active_settings.memory_database_path)
    ollama_provider = OllamaProvider(host=active_settings.ollama_host)
    catalog_provider = (
        model_catalog_provider if model_catalog_provider is not None else ollama_provider
    )
    chat_provider = llm_provider if llm_provider is not None else ollama_provider
    context_provider = model_context_provider
    if context_provider is None and llm_provider is None:
        context_provider = ollama_provider
    try:
        conversation_service = ConversationSessionService(
            model_catalog=catalog_provider,
            llm_provider=chat_provider,
            default_model=active_settings.default_model,
            model_context_provider=context_provider,
            max_context_messages=active_settings.max_context_messages,
            max_context_tokens=active_settings.max_context_tokens,
            reserved_output_tokens=active_settings.reserved_output_tokens,
            request_timeout_seconds=active_settings.request_timeout_seconds,
            max_retries=active_settings.max_retries,
            retry_base_delay_seconds=active_settings.retry_base_delay_seconds,
            max_concurrent_generations=active_settings.max_concurrent_generations,
            repository=repository,
            memory_repository=memory_store,
        )
    except Exception:
        memory_store.close()
        if database is not None:
            database.close()
        raise

    persistence_manager = PersistenceModeManager(
        service=conversation_service,
        preferences=preferences,
        database_path=active_settings.database_path,
        mode=persistence_mode,
        source=configuration_source,
        database=database,
        repository=repository,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if generated_token:
            logger.warning(
                "Generated temporary local API token. Copy it into the browser or "
                "your API client; it changes when the server restarts: %s",
                access_token,
            )
        try:
            yield
        finally:
            memory_store.close()
            persistence_manager.close()

    application = FastAPI(
        title="Akepson API",
        description="A local-first personal assistant API.",
        version=__version__,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )
    application.state.api_token = access_token
    application.state.diagnostics_environment = active_settings.environment
    application.state.diagnostics_default_model = active_settings.default_model
    application.state.persistence_manager = persistence_manager
    application.state.memory_store = memory_store
    application.state.persistence_mode = persistence_mode
    application.state.conversation_database = persistence_manager.database
    application.state.model_catalog_provider = catalog_provider
    application.state.conversation_service = conversation_service
    application.add_middleware(
        RequestBodySizeLimitMiddleware,
        max_body_bytes=active_settings.max_request_body_bytes,
    )
    application.add_middleware(ApiTokenMiddleware, token=access_token)
    application.add_middleware(
        SameOriginMiddleware,
        allow_tauri_origin=active_settings.allow_tauri_origin,
    )
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=LOCAL_ALLOWED_HOSTS,
    )
    if active_settings.allow_tauri_origin:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(TAURI_APP_ORIGINS),
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Accept", "Authorization", "Content-Type"],
            allow_credentials=False,
            max_age=300,
        )
    application.include_router(health_router)
    application.include_router(diagnostics_router)
    application.include_router(models_router)
    application.include_router(settings_router)
    application.include_router(memories_router)
    application.include_router(conversations_router)
    application.mount(
        "/assets",
        StaticFiles(directory=WEB_DIRECTORY / "assets"),
        name="web-assets",
    )

    @application.get("/", include_in_schema=False)
    def browser_client() -> FileResponse:
        """Serve the minimal same-origin browser client."""
        return FileResponse(WEB_DIRECTORY / "index.html")

    return application


app = create_app()
