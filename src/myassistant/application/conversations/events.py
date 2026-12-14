"""Provider-neutral events emitted while an assistant response is streaming."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StreamStarted:
    """Signals that the model request has started."""

    model: str


@dataclass(frozen=True, slots=True)
class StreamRetrying:
    """Signals that a transient failure will be retried before any output was sent."""

    attempt: int
    max_attempts: int
    delay_seconds: float


@dataclass(frozen=True, slots=True)
class StreamDelta:
    """Carries a small piece of newly generated assistant text."""

    content: str


@dataclass(frozen=True, slots=True)
class StreamCompleted:
    """Carries the complete assistant response after a successful turn."""

    content: str


@dataclass(frozen=True, slots=True)
class StreamFailed:
    """Carries a safe error code, message, and manual-retry hint for the client."""

    code: str
    message: str
    retryable: bool = False


AssistantStreamEvent = (
    StreamStarted | StreamRetrying | StreamDelta | StreamCompleted | StreamFailed
)
