"""FastAPI dependencies shared by API routes."""

from typing import cast

from fastapi import Request

from myassistant.application.conversations.session_service import ConversationSessionService
from myassistant.application.ports.model_catalog import ModelCatalogProvider


def get_model_catalog_provider(request: Request) -> ModelCatalogProvider:
    """Return the model catalogue adapter configured on the application."""
    provider = getattr(request.app.state, "model_catalog_provider", None)
    if provider is None:
        raise RuntimeError("The model catalogue provider has not been configured.")
    return cast(ModelCatalogProvider, provider)


def get_conversation_service(request: Request) -> ConversationSessionService:
    """Return the in-memory conversation service configured on the application."""
    service = getattr(request.app.state, "conversation_service", None)
    if service is None:
        raise RuntimeError("The conversation service has not been configured.")
    return cast(ConversationSessionService, service)
