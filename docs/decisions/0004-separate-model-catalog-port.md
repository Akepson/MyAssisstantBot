# ADR 0004: Keep model discovery behind a separate provider port

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

The assistant needs two related but distinct capabilities:

1. generate chat responses through a streaming model interface;
2. discover which models are installed or available from the configured runtime.

Not every model provider exposes catalogue metadata in the same way. Some integrations may support streaming chat but have no local model catalogue, while others may provide discovery and health information separately.

Putting every capability into one large provider interface would force implementations and test doubles to support methods they do not need.

## Decision

Keep `LLMProvider` focused on streaming chat. Define a separate application-owned `ModelCatalogProvider` protocol for listing installed models.

The domain represents catalogue entries using the provider-neutral immutable `AvailableModel` value. The Ollama infrastructure adapter converts its SDK response into that type. The `ListAvailableModels` use case depends only on the catalogue protocol.

The CLI uses that use case for its `models` and `doctor` commands and validates the selected model before starting a chat session.

Model downloads and destructive model-management actions remain explicit user operations. This first increment is read-only.

## Consequences

- Chat generation remains independent of provider catalogue details.
- Model catalogue behavior can be tested without a running Ollama service.
- A future provider can implement model discovery independently from chat generation.
- The CLI can show an actionable missing-model message before a conversation begins.
- The configured default model remains a setting; a per-session `--model` option does not silently change it.
- Adding pull, delete, or copy operations will require separate use cases, progress reporting, and explicit user intent.

## Revisit this decision when

A future provider needs model selection or health information that cannot be expressed as a catalogue. Add a focused capability protocol rather than expanding the chat contract indiscriminately.
