"""Read-only settings endpoint for the authenticated local client."""

from fastapi import APIRouter, Request

from myassistant.api.schemas import PersistenceSettingsResponse

router = APIRouter(prefix="/api/v1", tags=["settings"])


@router.get("/settings", response_model=PersistenceSettingsResponse)
def read_persistence_settings(request: Request) -> PersistenceSettingsResponse:
    """Return the active privacy mode without exposing machine-specific paths."""
    return PersistenceSettingsResponse(
        persistence_mode=request.app.state.persistence_mode,
    )
