"""Errors shared by provider adapters and application use cases."""


class LLMProviderError(Exception):
    """A safe, user-presentable provider error with explicit retry semantics."""

    def __init__(
        self,
        code: str,
        public_message: str,
        *,
        retryable: bool = False,
    ) -> None:
        super().__init__(public_message)
        self.code = code
        self.public_message = public_message
        self.retryable = retryable
