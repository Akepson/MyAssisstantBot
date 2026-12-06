# ADR 0002: Keep the assistant engine provider-neutral

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

The original `MyBot.py` script called Ollama directly from a terminal loop. That was a useful starting point, but a desktop application, web client, and CLI should not each implement their own model integration or conversation behavior.

The project also needs to keep its options open. Ollama is the first local runtime, but the rest of the application should not need to change when another provider is evaluated.

## Decision

Define an application-owned `LLMProvider` protocol and normalize provider output into `ProviderChunk` values. Keep conversation message types and stream events in the domain/application layers. Implement Ollama as an infrastructure adapter.

The application use case `StreamAssistantReply` owns request validation, context selection, stream event ordering, safe error conversion, and completion behavior. Clients own the session history and may append an assistant response only after a completed event.

## Consequences

- The core assistant flow can be tested using a fake provider without a local model.
- Provider SDK types and errors remain inside the infrastructure adapter.
- The same application use case can be called from CLI, FastAPI, and future desktop/web integrations.
- The current context window is a message-count bound. Token-aware budgeting remains a later improvement.
- The first CLI session is ephemeral. Persistence and long-term memory are separate, explicit features.

## Revisit this decision when

A provider-specific capability cannot be expressed cleanly through the current port. Extend the port only for a real use case, or expose an optional capability through a separate protocol rather than importing provider types into the application layer.
