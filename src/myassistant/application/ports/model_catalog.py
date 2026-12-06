"""Application-owned contract for discovering installed language models."""

from typing import Protocol

from myassistant.domain.models.available_model import AvailableModel


class ModelCatalogProvider(Protocol):
    """The interface required by model discovery use cases."""

    async def list_models(self) -> tuple[AvailableModel, ...]:
        """Return the models currently installed by the configured provider."""
        ...
