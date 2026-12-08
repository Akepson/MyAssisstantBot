"""Tests for bearer-token authentication on the versioned API."""

import asyncio

from httpx import ASGITransport, AsyncClient

from myassistant.api.app import create_app
from myassistant.config.settings import Settings
from myassistant.domain.models.available_model import AvailableModel


TOKEN = "test-api-token-0123456789-abcdefghijklmnop"


class FakeModelCatalog:
    async def list_models(self) -> tuple[AvailableModel, ...]:
        return (AvailableModel(name="llama3.2:latest"),)


def _create_auth_app():
    return create_app(
        model_catalog_provider=FakeModelCatalog(),
        settings=Settings(
            _env_file=None,
            environment="development",
            api_token=TOKEN,
        ),
    )


def test_versioned_api_requires_a_bearer_token() -> None:
    async def request() -> tuple[int, dict[str, object], str | None]:
        transport = ASGITransport(app=_create_auth_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.get("/api/v1/models")
        return response.status_code, response.json(), response.headers.get("www-authenticate")

    status_code, payload, challenge = asyncio.run(request())

    assert status_code == 401
    assert payload["detail"]["code"] == "authentication_required"
    assert challenge == "Bearer"


def test_invalid_bearer_token_is_rejected() -> None:
    async def request() -> int:
        transport = ASGITransport(app=_create_auth_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.get(
                "/api/v1/models",
                headers={"Authorization": "Bearer wrong-token"},
            )
        return response.status_code

    assert asyncio.run(request()) == 401


def test_valid_bearer_token_allows_api_access() -> None:
    async def request() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=_create_auth_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.get(
                "/api/v1/models",
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(request())

    assert status_code == 200
    assert payload["models"][0]["name"] == "llama3.2:latest"


def test_duplicate_authorization_headers_are_rejected() -> None:
    async def request() -> int:
        transport = ASGITransport(app=_create_auth_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.get(
                "/api/v1/models",
                headers=[
                    ("Authorization", f"Bearer {TOKEN}"),
                    ("Authorization", f"Bearer {TOKEN}"),
                ],
            )
        return response.status_code

    assert asyncio.run(request()) == 401


def test_health_and_browser_assets_remain_public() -> None:
    async def request() -> tuple[int, int, int]:
        transport = ASGITransport(app=_create_auth_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            health = await client.get("/health")
            page = await client.get("/")
            asset = await client.get("/assets/app.js")
        return health.status_code, page.status_code, asset.status_code

    assert asyncio.run(request()) == (200, 200, 200)


def test_api_token_is_not_embedded_in_served_html() -> None:
    async def request() -> str:
        transport = ASGITransport(app=_create_auth_app())
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            response = await client.get("/")
        return response.text

    assert TOKEN not in asyncio.run(request())


def test_development_app_generates_a_token_when_none_is_configured() -> None:
    application = create_app(
        model_catalog_provider=FakeModelCatalog(),
        settings=Settings(_env_file=None, environment="development"),
    )

    assert isinstance(application.state.api_token, str)
    assert len(application.state.api_token) >= 32
