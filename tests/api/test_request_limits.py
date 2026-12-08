"""Tests for request-body size limits."""

import asyncio
from collections.abc import AsyncIterator

from httpx import ASGITransport, AsyncByteStream, AsyncClient

from myassistant.api.app import create_app
from myassistant.config.settings import Settings


class OversizedChunkedBody(AsyncByteStream):
    """Stream a body larger than the limit without sending Content-Length."""

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b"x" * 700
        yield b"x" * 400

    async def aclose(self) -> None:
        return None


def _create_app():
    return create_app(
        settings=Settings(
            _env_file=None,
            max_request_body_bytes=1_024,
            environment="test",
        )
    )


def test_rejects_request_with_content_length_over_limit() -> None:
    async def request() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=_create_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.post(
                "/api/v1/conversations",
                content=b"x" * 1_025,
                headers={"Content-Type": "application/json"},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(request())

    assert status_code == 413
    assert payload["detail"]["code"] == "request_body_too_large"


def test_rejects_streamed_body_over_limit_without_content_length() -> None:
    async def request() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=_create_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.post(
                "/api/v1/conversations",
                content=OversizedChunkedBody(),
                headers={"Content-Type": "application/json"},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(request())

    assert status_code == 413
    assert payload["detail"]["code"] == "request_body_too_large"


def test_allows_request_body_at_or_below_limit() -> None:
    async def request() -> int:
        transport = ASGITransport(app=_create_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.request("GET", "/health", content=b"x" * 1_024)
        return response.status_code

    assert asyncio.run(request()) == 200
