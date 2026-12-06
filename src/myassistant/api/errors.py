"""Safe HTTP error translation helpers."""

from fastapi import HTTPException, status

from myassistant.application.ports.errors import LLMProviderError


def provider_error_response(exc: LLMProviderError) -> HTTPException:
    """Translate a provider failure into a safe HTTP response."""
    response_status = (
        status.HTTP_503_SERVICE_UNAVAILABLE
        if exc.code == "provider_unavailable"
        else status.HTTP_502_BAD_GATEWAY
    )
    return HTTPException(
        status_code=response_status,
        detail={"code": exc.code, "message": exc.public_message},
    )
