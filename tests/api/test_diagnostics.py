"""Privacy tests for the authenticated diagnostics export."""

import asyncio
from collections.abc import Sequence
from pathlib import Path

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from myassistant.api.app import create_app
from myassistant.application.ports.errors import LLMProviderError
from myassistant.config.settings import Settings
from myassistant.domain.models.available_model import AvailableModel

TOKEN = "diagnostics-test-token-0123456789-abcdef"


class FakeModelCatalog:
    def __init__(
        self,
        models: Sequence[AvailableModel] = (),
        error: LLMProviderError | None = None,
    ) -> None:
        self.models = tuple(models)
        self.error = error

    async def list_models(self) -> tuple[AvailableModel, ...]:
        if self.error is not None:
            raise self.error
        return self.models


def _create_app(tmp_path: Path, provider: FakeModelCatalog) -> FastAPI:
    return create_app(
        model_catalog_provider=provider,
        settings=Settings(
            _env_file=None,
            environment="production",
            api_token=TOKEN,
            ollama_host="http://10.23.45.67:11434",
            persistence_settings_path=tmp_path / "settings.json",
            database_path=tmp_path / "history.sqlite3",
            memory_database_path=tmp_path / "memory.sqlite3",
        ),
    )


def _request(
    application: FastAPI,
    *,
    include_token: bool = True,
) -> tuple[int, dict[str, object]]:
    async def run() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=application)
        headers = {"Authorization": f"Bearer {TOKEN}"} if include_token else {}
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            response = await client.get("/api/v1/diagnostics", headers=headers)
        return response.status_code, response.json()

    return asyncio.run(run())


def test_diagnostics_report_contains_only_coarse_runtime_information(tmp_path: Path) -> None:
    application = _create_app(
        tmp_path,
        FakeModelCatalog(
            models=(AvailableModel(name="llama3.2:latest"), AvailableModel(name="qwen2.5:latest"))
        ),
    )
    status_code, payload = _request(application)

    assert status_code == 200
    assert payload["schema_version"] == 1
    assert payload["app_version"] == "0.1.0"
    assert payload["operating_system"] in {"macOS", "Windows", "Linux", "Other"}
    assert isinstance(payload["python_version"], str)
    assert payload["environment"] == "production"
    assert payload["persistence_mode"] == "ephemeral"
    assert payload["default_model"] == "llama3.2"
    assert payload["model_provider_available"] is True
    assert payload["installed_model_count"] == 2

    serialized = str(payload)
    for forbidden in (
        TOKEN,
        str(tmp_path),
        "10.23.45.67",
        "api_token",
        "ollama_host",
        "conversation",
        "memory",
    ):
        assert forbidden not in serialized


def test_diagnostics_reports_provider_unavailable_without_exception_details(
    tmp_path: Path,
) -> None:
    application = _create_app(
        tmp_path,
        FakeModelCatalog(
            error=LLMProviderError(
                code="provider_unavailable",
                public_message="Could not connect to http://192.0.2.44:11434",
            )
        ),
    )
    status_code, payload = _request(application)

    assert status_code == 200
    assert payload["model_provider_available"] is False
    assert payload["installed_model_count"] is None
    assert "192.0.2.44" not in str(payload)
    assert "Could not connect" not in str(payload)


def test_diagnostics_endpoint_requires_the_bearer_token(tmp_path: Path) -> None:
    application = _create_app(tmp_path, FakeModelCatalog())
    status_code, payload = _request(application, include_token=False)

    assert status_code == 401
    assert payload["detail"]["code"] == "authentication_required"
