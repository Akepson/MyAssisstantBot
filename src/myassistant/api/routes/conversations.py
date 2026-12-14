"""Ephemeral conversation and Server-Sent Events endpoints."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse

from myassistant.api.dependencies import get_conversation_service
from myassistant.api.errors import provider_error_response
from myassistant.api.responses import ClosingStreamingResponse
from myassistant.api.schemas import (
    ConversationDetailResponse,
    ConversationExportDocument,
    ConversationExportItem,
    ConversationListResponse,
    ConversationMessageResponse,
    ConversationResponse,
    ConversationSummaryResponse,
    CreateConversationRequest,
    MessageRequest,
    RenameConversationRequest,
)
from myassistant.application.async_iterators import close_async_iterator
from myassistant.application.conversations.events import (
    AssistantStreamEvent,
    StreamCompleted,
    StreamDelta,
    StreamFailed,
    StreamRetrying,
    StreamStarted,
)
from myassistant.application.conversations.session_service import (
    ConversationBusyError,
    ConversationNotFoundError,
    ConversationSession,
    ConversationSessionService,
    ModelNotAvailableError,
)
from myassistant.application.ports.errors import LLMProviderError
from myassistant.domain.conversations.message import ChatMessage, MessageRole

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@router.get("", response_model=ConversationListResponse)
def list_conversations(
    service: Annotated[ConversationSessionService, Depends(get_conversation_service)],
) -> ConversationListResponse:
    """List current-process conversations, most recently active first."""
    return ConversationListResponse(
        conversations=[_conversation_summary(session) for session in service.list_conversations()]
    )


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: CreateConversationRequest,
    service: Annotated[ConversationSessionService, Depends(get_conversation_service)],
) -> ConversationResponse:
    """Create a new ephemeral session using an installed local model."""
    try:
        session = await service.create_conversation(payload.model)
    except ModelNotAvailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "model_not_found", "message": str(exc)},
        ) from exc
    except LLMProviderError as exc:
        raise provider_error_response(exc) from exc

    return ConversationResponse(
        id=session.conversation.id,
        model=session.model,
        created_at=session.conversation.created_at,
    )


@router.get("/export")
def export_conversations(
    service: Annotated[ConversationSessionService, Depends(get_conversation_service)],
) -> JSONResponse:
    """Download all current conversations as a versioned JSON document."""
    document = _conversation_export_document(service.list_conversations())
    return JSONResponse(
        content=document.model_dump(mode="json"),
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="myassistant-conversations.json"',
        },
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: UUID,
    service: Annotated[ConversationSessionService, Depends(get_conversation_service)],
) -> ConversationDetailResponse:
    """Return one in-memory conversation and its completed messages."""
    try:
        session = service.get_session(conversation_id)
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "conversation_not_found", "message": str(exc)},
        ) from exc

    return ConversationDetailResponse(
        **_conversation_summary(session).model_dump(),
        messages=[
            _conversation_message_response(message) for message in session.conversation.messages
        ],
    )


@router.get("/{conversation_id}/export")
def export_conversation(
    conversation_id: UUID,
    service: Annotated[ConversationSessionService, Depends(get_conversation_service)],
) -> JSONResponse:
    """Download one completed conversation as a versioned JSON document."""
    try:
        session = service.get_session(conversation_id)
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "conversation_not_found", "message": str(exc)},
        ) from exc

    document = _conversation_export_document((session,))
    return JSONResponse(
        content=document.model_dump(mode="json"),
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": (
                f'attachment; filename="myassistant-conversation-{conversation_id}.json"'
            ),
        },
    )


@router.patch("/{conversation_id}", response_model=ConversationSummaryResponse)
def rename_conversation(
    conversation_id: UUID,
    payload: RenameConversationRequest,
    service: Annotated[ConversationSessionService, Depends(get_conversation_service)],
) -> ConversationSummaryResponse:
    """Rename one temporary conversation."""
    try:
        session = service.rename_conversation(conversation_id, payload.title)
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "conversation_not_found", "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "invalid_conversation_title", "message": str(exc)},
        ) from exc
    return _conversation_summary(session)


@router.post("/{conversation_id}/messages")
def send_message(
    conversation_id: UUID,
    payload: MessageRequest,
    service: Annotated[ConversationSessionService, Depends(get_conversation_service)],
) -> ClosingStreamingResponse:
    """Stream normalized assistant events for one user message."""
    try:
        events = service.stream_reply(
            conversation_id=conversation_id,
            content=payload.content,
        )
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "conversation_not_found", "message": str(exc)},
        ) from exc
    except ConversationBusyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "conversation_busy", "message": str(exc)},
        ) from exc

    return ClosingStreamingResponse(
        _encode_sse(events),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_all_conversations(
    service: Annotated[ConversationSessionService, Depends(get_conversation_service)],
) -> Response:
    """Permanently remove every conversation currently held by this API process."""
    try:
        service.delete_all_conversations()
    except ConversationBusyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "conversation_busy", "message": str(exc)},
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: UUID,
    service: Annotated[ConversationSessionService, Depends(get_conversation_service)],
) -> Response:
    """Remove an ephemeral session from memory."""
    try:
        service.delete_conversation(conversation_id)
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "conversation_not_found", "message": str(exc)},
        ) from exc
    except ConversationBusyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "conversation_busy", "message": str(exc)},
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _conversation_export_document(
    sessions: tuple[ConversationSession, ...],
) -> ConversationExportDocument:
    """Build an export containing committed user/assistant messages only."""
    return ConversationExportDocument(
        exported_at=datetime.now(UTC),
        conversations=[
            ConversationExportItem(
                id=session.conversation.id,
                title=session.title,
                model=session.model,
                created_at=session.conversation.created_at,
                updated_at=session.conversation.updated_at,
                messages=[
                    _conversation_message_response(message)
                    for message in session.conversation.messages
                ],
            )
            for session in sessions
        ],
    )


def _conversation_message_response(message: ChatMessage) -> ConversationMessageResponse:
    """Map only committed user and assistant messages to the public API role contract."""
    if message.role is MessageRole.USER:
        role: Literal["user", "assistant"] = "user"
    elif message.role is MessageRole.ASSISTANT:
        role = "assistant"
    else:
        raise ValueError("System messages are not part of the public conversation history.")

    return ConversationMessageResponse(role=role, content=message.content)


def _conversation_summary(session: ConversationSession) -> ConversationSummaryResponse:
    """Convert an application session to its public metadata contract."""
    conversation = session.conversation
    return ConversationSummaryResponse(
        id=conversation.id,
        title=session.title,
        model=session.model,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=len(conversation.messages),
        is_active=conversation.active_turn is not None,
    )


async def _encode_sse(
    events: AsyncIterator[AssistantStreamEvent],
) -> AsyncIterator[str]:
    """Encode application events as named, UTF-8 friendly SSE messages."""
    try:
        async for event in events:
            payload: dict[str, object]
            if isinstance(event, StreamStarted):
                event_name = "message.started"
                payload = {"model": event.model}
            elif isinstance(event, StreamRetrying):
                event_name = "message.retrying"
                payload = {
                    "attempt": event.attempt,
                    "max_attempts": event.max_attempts,
                    "delay_seconds": event.delay_seconds,
                }
            elif isinstance(event, StreamDelta):
                event_name = "message.delta"
                payload = {"content": event.content}
            elif isinstance(event, StreamCompleted):
                event_name = "message.completed"
                payload = {"content": event.content}
            elif isinstance(event, StreamFailed):
                event_name = "message.failed"
                payload = {
                    "code": event.code,
                    "message": event.message,
                    "retryable": event.retryable,
                }
            else:
                continue

            yield f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
    finally:
        await close_async_iterator(events)
