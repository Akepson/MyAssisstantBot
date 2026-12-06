"""Provider-neutral information about a model installed for local use."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AvailableModel:
    """The small, stable subset of model metadata used by the application."""

    name: str
    size_bytes: int | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A model name cannot be empty.")
        if self.size_bytes is not None and self.size_bytes < 0:
            raise ValueError("Model size cannot be negative.")
