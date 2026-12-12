"""Read and update the active local persistence mode."""

from fastapi import APIRouter, HTTPException, Request, status

from myassistant.api.schemas import (
    LocalHistoryDeletionResponse,
    PersistenceSettingsResponse,
    UpdatePersistenceModeRequest,
)
from myassistant.application.conversations.session_service import ConversationBusyError
from myassistant.infrastructure.persistence.manager import PersistenceModeChangeError

router = APIRouter(prefix="/api/v1", tags=["settings"])


@router.get("/settings", response_model=PersistenceSettingsResponse)
def read_persistence_settings(request: Request) -> PersistenceSettingsResponse:
    """Return the active mode and its configuration source."""
    manager = request.app.state.persistence_manager
    return PersistenceSettingsResponse(**manager.snapshot())


@router.put("/settings/persistence", response_model=PersistenceSettingsResponse)
def update_persistence_mode(
    payload: UpdatePersistenceModeRequest,
    request: Request,
) -> PersistenceSettingsResponse:
    """Persistently switch between ephemeral and local conversation history."""
    manager = request.app.state.persistence_manager
    try:
        snapshot = manager.change_mode(payload.persistence_mode)
    except ConversationBusyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "conversation_busy",
                "message": "Stop the active model response before changing privacy settings.",
            },
        ) from exc
    except PersistenceModeChangeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "persistence_update_failed",
                "message": (
                    "The privacy setting could not be changed. The previous mode remains active."
                ),
            },
        ) from exc

    request.app.state.persistence_mode = snapshot["persistence_mode"]
    request.app.state.conversation_database = manager.database
    return PersistenceSettingsResponse(**snapshot)



@router.delete("/settings/persistence/history", response_model=LocalHistoryDeletionResponse)
def delete_local_history(request: Request) -> LocalHistoryDeletionResponse:
    """Remove all local conversation data and turn persistence off."""
    manager = request.app.state.persistence_manager
    try:
        conversations_deleted, database_file_removed = manager.delete_local_history()
    except ConversationBusyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "conversation_busy",
                "message": "Stop the active model response before removing local history.",
            },
        ) from exc
    except PersistenceModeChangeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "local_history_deletion_failed",
                "message": str(exc),
            },
        ) from exc
    finally:
        request.app.state.persistence_mode = manager.snapshot()["persistence_mode"]
        request.app.state.conversation_database = manager.database

    return LocalHistoryDeletionResponse(
        conversations_deleted=conversations_deleted,
        database_file_removed=database_file_removed,
    )
