"""Health endpoint used by local clients and process supervisors."""

from fastapi import APIRouter

from myassistant import __version__
from myassistant.api.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, include_in_schema=False)
def health_check() -> HealthResponse:
    """Confirm that the API is responsive without exposing machine details."""
    return HealthResponse(version=__version__)
