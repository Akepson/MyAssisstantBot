"""Explicit-consent CRUD and export endpoints for long-term memory."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse

from myassistant.api.schemas import (
    MemoryDeletionResponse,
    MemoryExportDocument,
    MemoryItemResponse,
    MemoryListResponse,
    MemoryWriteRequest,
)
from myassistant.domain.memory.entities import MemoryCategory, MemoryItem
from myassistant.infrastructure.persistence.memory_manager import (
    MemoryNotFoundError,
    MemoryStoreError,
    MemoryStoreManager,
)

router = APIRouter(prefix="/api/v1/memories", tags=["memory"])


def _manager(request: Request) -> MemoryStoreManager:
    manager = getattr(request.app.state, "memory_store", None)
    if not isinstance(manager, MemoryStoreManager):
        raise RuntimeError("The local memory store has not been configured.")
    return manager


def _item_response(item: MemoryItem) -> MemoryItemResponse:
    return MemoryItemResponse(
        id=item.id,
        content=item.content,
        category=item.category.value,
        created_at=item.created_at,
        updated_at=item.updated_at,
        consented_at=item.consented_at,
        provenance=item.provenance,
    )


def _store_error(exc: MemoryStoreError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={"code": "memory_store_unavailable", "message": str(exc)},
    )


@router.get("", response_model=MemoryListResponse)
def list_memories(request: Request) -> MemoryListResponse:
    """List approved memories; an empty request creates no database file."""
    manager = _manager(request)
    try:
        items = manager.list()
    except MemoryStoreError as exc:
        raise _store_error(exc) from exc
    return MemoryListResponse(
        memories=[_item_response(item) for item in items],
        database_available=manager.database_available,
    )


@router.get("/export")
def export_memories(request: Request) -> JSONResponse:
    """Download a versioned export of approved memories only."""
    manager = _manager(request)
    try:
        items = manager.list()
    except MemoryStoreError as exc:
        raise _store_error(exc) from exc
    document = MemoryExportDocument(
        exported_at=datetime.now(UTC),
        memories=[_item_response(item) for item in items],
    )
    return JSONResponse(
        content=document.model_dump(mode="json"),
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="akepson-memories.json"',
        },
    )


@router.post("", response_model=MemoryItemResponse, status_code=status.HTTP_201_CREATED)
def create_memory(payload: MemoryWriteRequest, request: Request) -> MemoryItemResponse:
    """Persist a memory only when the caller explicitly confirms consent."""
    try:
        item = _manager(request).create_memory(payload.content, MemoryCategory(payload.category))
    except MemoryStoreError as exc:
        raise _store_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "invalid_memory", "message": str(exc)},
        ) from exc
    return _item_response(item)


@router.put("/{memory_id}", response_model=MemoryItemResponse)
def update_memory(
    memory_id: UUID,
    payload: MemoryWriteRequest,
    request: Request,
) -> MemoryItemResponse:
    """Update an approved memory after the user confirms the edit."""
    try:
        item = _manager(request).update_memory(
            memory_id, payload.content, MemoryCategory(payload.category)
        )
    except MemoryNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "memory_not_found", "message": str(exc)},
        ) from exc
    except MemoryStoreError as exc:
        raise _store_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "invalid_memory", "message": str(exc)},
        ) from exc
    return _item_response(item)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(memory_id: UUID, request: Request) -> None:
    """Delete one approved memory without modifying conversation history."""
    try:
        deleted = _manager(request).delete(memory_id)
    except MemoryStoreError as exc:
        raise _store_error(exc) from exc
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "memory_not_found", "message": "Memory item was not found."},
        )


@router.delete("", response_model=MemoryDeletionResponse)
def delete_all_memories(request: Request) -> MemoryDeletionResponse:
    """Clear approved memories and remove the separate memory database file."""
    try:
        deleted, file_removed = _manager(request).delete_all_memories()
    except MemoryStoreError as exc:
        raise _store_error(exc) from exc
    return MemoryDeletionResponse(memories_deleted=deleted, database_file_removed=file_removed)
