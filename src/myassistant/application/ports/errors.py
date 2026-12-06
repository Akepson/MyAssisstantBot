"""Errors shared by provider adapters and application use cases."""


class LLMProviderError(Exception):
    """A safe, user-presentable error raised by a model provider."""

    def __init__(self, code: str, public_message: str) -> None:
        super().__init__(public_message)
        self.code = code
        self.public_message = public_message
