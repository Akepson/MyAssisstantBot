"""Tests for the available-model discovery use case."""

import asyncio
from collections.abc import Sequence

from myassistant.application.models.list_available_models import ListAvailableModels
from myassistant.domain.models.available_model import AvailableModel


class FakeModelCatalog:
    def __init__(self, models: Sequence[AvailableModel]) -> None:
        self.models = tuple(models)

    async def list_models(self) -> tuple[AvailableModel, ...]:
        return self.models


def test_list_available_models_returns_provider_neutral_metadata() -> None:
    expected = (
        AvailableModel(name="llama3.2:latest", size_bytes=2_000_000_000),
        AvailableModel(name="qwen2.5:latest", parameter_size="7B"),
    )
    use_case = ListAvailableModels(FakeModelCatalog(expected))

    actual = asyncio.run(use_case.execute())

    assert actual == expected
