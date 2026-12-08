"""Tests for the read-only model catalogue API."""

import asyncio
from collections.abc import Sequence

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from myassistant.api.app import create_app
from myassistant.application.ports.errors import LLMProviderError
from myassistant.config.settings import Settings
from myassistant.domain.models.available_model import AvailableModel


class FakeModelCatalog:
    """Small in-memory implementation of the model catalogue port."""

    def __init__(
        self,
        models: Sequence[AvailableModel] = (),
        error: LLMProviderError | None = None,
    ) -> None:
        self.models = tuple(models)
        self.error = error

    async def list_models(self) -> tuple[AvailableModel, ...]:
        """Return configured fake models or raise a configured provider error."""
        if self.error is not None:
            raise self.error
        return self.models


def _request_models(application: FastAPI) -> tuple[int, dict[str, object]]:
    async def request() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            response = await client.get("/api/v1/models")
        return response.status_code, response.json()

    return asyncio.run(request())


def test_models_endpoint_returns_installed_model_metadata() -> None:
    application = create_app(
        settings=Settings(_env_file=None, environment="test"),
        model_catalog_provider=FakeModelCatalog(
            [
                AvailableModel(
                    name="llama3:latest",
                    size_bytes=4_600_000_000,
                    parameter_size="8.0B",
                    quantization_level="Q4_0",
                ),
                AvailableModel(name="qwen2.5:latest"),
            ]
        ),
    )

    status_code, payload = _request_models(application)

    assert status_code == 200
    assert payload == {
        "models": [
            {
                "name": "llama3:latest",
                "size_bytes": 4_600_000_000,
                "parameter_size": "8.0B",
                "quantization_level": "Q4_0",
            },
            {
                "name": "qwen2.5:latest",
                "size_bytes": None,
                "parameter_size": None,
                "quantization_level": None,
            },
        ]
    }


def test_models_endpoint_returns_service_unavailable_without_leaking_details() -> None:
    application = create_app(
        settings=Settings(_env_file=None, environment="test"),
        model_catalog_provider=FakeModelCatalog(
            error=LLMProviderError(
                code="provider_unavailable",
                public_message="Could not connect to Ollama. Make sure it is running.",
            )
        ),
    )

    status_code, payload = _request_models(application)

    assert status_code == 503
    assert payload == {
        "detail": {
            "code": "provider_unavailable",
            "message": "Could not connect to Ollama. Make sure it is running.",
        }
    }


def test_models_endpoint_maps_provider_errors_to_bad_gateway() -> None:
    application = create_app(
        settings=Settings(_env_file=None, environment="test"),
        model_catalog_provider=FakeModelCatalog(
            error=LLMProviderError(
                code="provider_error",
                public_message="Ollama returned an error while listing installed models.",
            )
        ),
    )

    status_code, payload = _request_models(application)

    assert status_code == 502
    assert payload == {
        "detail": {
            "code": "provider_error",
            "message": "Ollama returned an error while listing installed models.",
        }
    }
