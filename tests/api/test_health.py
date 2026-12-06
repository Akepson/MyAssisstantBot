"""Tests for the public health endpoint."""

import asyncio

from httpx import ASGITransport, AsyncClient

from myassistant.api.app import app


def test_health_endpoint_returns_minimal_status() -> None:
    async def request_health() -> dict[str, object]:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/health")
        assert response.status_code == 200
        return response.json()

    payload = asyncio.run(request_health())

    assert payload == {
        "status": "ok",
        "service": "myassistantbot",
        "version": "0.1.0",
    }
