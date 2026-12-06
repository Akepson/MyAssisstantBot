"""Provider-neutral events emitted while an assistant response is streaming."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StreamStarted:
    """Signals that the model request has started."""

    model: str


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
    """Carries a safe error code and message for the client."""

    code: str
    message: str


AssistantStreamEvent = StreamStarted | StreamDelta | StreamCompleted | StreamFailed
