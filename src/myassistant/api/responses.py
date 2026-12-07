"""Streaming HTTP responses that close their body iterators on disconnect."""

from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from myassistant.application.async_iterators import close_async_iterator


class ClosingStreamingResponse(StreamingResponse):
    """Ensure the streaming body generator is closed after every response exit."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            await close_async_iterator(self.body_iterator)
