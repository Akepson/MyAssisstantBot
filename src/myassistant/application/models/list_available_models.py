"""Use case for discovering models available to the assistant."""

from myassistant.application.ports.model_catalog import ModelCatalogProvider
from myassistant.domain.models.available_model import AvailableModel


class ListAvailableModels:
    """List installed models without exposing provider SDK types to callers."""

    def __init__(self, provider: ModelCatalogProvider) -> None:
        self._provider = provider

    async def execute(self) -> tuple[AvailableModel, ...]:
        """Return a stable list of models installed by the selected provider."""
        return await self._provider.list_models()
