"""Tests for loopback Host and same-origin browser request protections."""

import asyncio
from collections.abc import AsyncIterator, Sequence

from httpx import ASGITransport, AsyncClient

from myassistant.api.app import create_app
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.config.settings import Settings
from myassistant.domain.conversations.message import ChatMessage
from myassistant.domain.models.available_model import AvailableModel


class FakeModelCatalog:
    async def list_models(self) -> tuple[AvailableModel, ...]:
        return (AvailableModel(name="llama3.2:latest"),)


class FakeLLMProvider:
    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        yield ProviderChunk(content="Hello")


def _create_test_app(*, allow_tauri_origin: bool = False):
    return create_app(
        model_catalog_provider=FakeModelCatalog(),
        llm_provider=FakeLLMProvider(),
        settings=Settings(
            _env_file=None,
            environment="test",
            allow_tauri_origin=allow_tauri_origin,
        ),
    )


def test_rejects_untrusted_host_header() -> None:
    async def request() -> int:
        transport = ASGITransport(app=_create_test_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.get("/health", headers={"Host": "attacker.example"})
        return response.status_code

    assert asyncio.run(request()) == 400


def test_allows_loopback_hosts() -> None:
    async def request() -> tuple[int, int]:
        app = _create_test_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            ip_response = await client.get("/health")
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
            localhost_response = await client.get("/health")
        return ip_response.status_code, localhost_response.status_code

    assert asyncio.run(request()) == (200, 200)


def test_rejects_cross_origin_conversation_creation() -> None:
    async def request() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=_create_test_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.post(
                "/api/v1/conversations",
                json={},
                headers={"Origin": "https://attacker.example"},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(request())

    assert status_code == 403
    assert payload["detail"]["code"] == "origin_not_allowed"


def test_rejects_null_and_mismatched_port_origins() -> None:
    async def request() -> tuple[int, int]:
        transport = ASGITransport(app=_create_test_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            null_origin = await client.post(
                "/api/v1/conversations",
                json={},
                headers={"Origin": "null"},
            )
            wrong_port = await client.post(
                "/api/v1/conversations",
                json={},
                headers={"Origin": "http://127.0.0.1:9999"},
            )
        return null_origin.status_code, wrong_port.status_code

    assert asyncio.run(request()) == (403, 403)


def test_allows_same_origin_browser_requests() -> None:
    async def request() -> int:
        transport = ASGITransport(app=_create_test_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.post(
                "/api/v1/conversations",
                json={},
                headers={"Origin": "http://127.0.0.1:8000"},
            )
        return response.status_code

    assert asyncio.run(request()) == 201


def test_allows_requests_without_origin_for_local_cli_clients() -> None:
    async def request() -> int:
        transport = ASGITransport(app=_create_test_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.post("/api/v1/conversations", json={})
        return response.status_code

    assert asyncio.run(request()) == 201



def test_rejects_tauri_origin_unless_desktop_mode_is_enabled() -> None:
    async def request() -> tuple[int, int]:
        app = _create_test_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            disabled = await client.post(
                "/api/v1/conversations",
                json={},
                headers={"Origin": "tauri://localhost"},
            )
        app = _create_test_app(allow_tauri_origin=True)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            enabled = await client.post(
                "/api/v1/conversations",
                json={},
                headers={"Origin": "tauri://localhost"},
            )
        return disabled.status_code, enabled.status_code

    assert asyncio.run(request()) == (403, 201)


def test_tauri_origin_cors_preflight_is_limited_to_known_app_origins() -> None:
    async def request() -> tuple[int, str | None, int]:
        transport = ASGITransport(app=_create_test_app(allow_tauri_origin=True))
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            allowed = await client.options(
                "/api/v1/conversations",
                headers={
                    "Origin": "http://tauri.localhost",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            rejected = await client.post(
                "/api/v1/conversations",
                json={},
                headers={"Origin": "https://tauri.localhost"},
            )
        return (
            allowed.status_code,
            allowed.headers.get("access-control-allow-origin"),
            rejected.status_code,
        )

    assert asyncio.run(request()) == (200, "http://tauri.localhost", 403)
